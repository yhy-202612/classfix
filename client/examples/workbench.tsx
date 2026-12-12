import { useLayoutEffect, useRef, useState, type CSSProperties, type ReactNode } from 'react'
import { GlassButton, GlassTabs } from '@/components/liquid-glass'
import { GlassInput } from '@/components/liquid-glass/glass-input'
import { GlassSelect } from '@/components/liquid-glass/glass-select'
import { Switch } from '@/components/liquid-glass/controls/Switch'
import './workbench.css'

type Choice = {value: string, label: string}
type Item = {text: string, disabled: boolean}
type Group = {kind:'column'|'row'|'grid'|'panel', children:Block[], severity?:string}
type Control = {id:string, label:string, disabled:boolean, hint:string}
type Block = {grow?:boolean} & (Group | {kind:'text', role:string, text:string, status?:string} |
  {kind:'icon',name:string} | {kind:'rule'} | {kind:'progress',value:number,max:number} | (Control & (
  {kind:'button',role:string,text:string} | {kind:'switch',text:string,checked:boolean} |
  {kind:'select',value:number,choices:string[]} | {kind:'list',value:number,choices:Item[]} |
  {kind:'field',name:string})))
type Page = {title:string, detail:string, body:Block|null, stage:number}
export type Shell = {route:string,header:Choice[],rail:Choice[],account:string[],capture:boolean,page?:Page,crossing:Record<string,Page>}
export type Commands = {
  navigate:(route:string)=>void, capture:()=>void,
  interact:(route:string,id:string,verb:string,value:string,done:(ok:boolean)=>void)=>void
}
const order = ['settings','modules','home','history','aid','video','audio','check','ppt_track','goose','wallpaper','account']
const glyphs:Record<string,string>={
  logo:'M3 5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2v11H3zM8 21h8m-4-5v5M6 10h3l2-4 2 7 2-4h3',
  aid:'M13 2 3 14h8l-1 8 11-12h-8z',video:'M3 5h18v14H3zM10 9l5 3-5 3z',
  audio:'M3 9h4l5-4v14l-5-4H3zM16 8a6 6 0 0 1 0 8m3-11a10 10 0 0 1 0 14',
  check:'M8 5H4v16h16V5h-4M8 3h8v4H8zm0 10 3 3 5-5',
  ppt_track:'M3 4h18v12H3zM12 16v5M8 21h8M11 7l4 3-4 3z',
  wallpaper:'M3 5h18v14H3zm0 10 5-5 5 5 3-3 5 5M16 8h.2',
  goose:'M4 13c0 10 17 9 14 0l-1-4 5-1-3-3a4 4 0 0 0-7 2v5l-8-2zM9 20v2m5-2v2',
  account:'M16 8a4 4 0 1 1-8 0 4 4 0 1 1 8 0M4 21a8 7 0 0 1 16 0',
  capture:'M3 8V4h4m10 0h4v4m0 8v4h-4M7 20H3v-4M16 12a4 4 0 1 0-8 0 4 4 0 0 0 8 0'
}
function Icon({name}:{name:string}){
  return <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor"
    strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round" aria-hidden><path d={glyphs[name]}/></svg>
}

// A single strip in page-width units. While the marker travels, stage new
// surfaces transparently *inside* the viewport. Off-screen glass is culled by
// the upstream IntersectionObserver and would otherwise have no shadow.
type Scene = {id:string, node:ReactNode, slot:number}
type Trip = {id:string, cells:Scene[]}
type Flight = {animation:Animation, from:number, to:number}

function position(flight:Flight|null){
  if(!flight)return 0
  const t=flight.animation.effect?.getComputedTiming().progress??0
  return flight.from+(flight.to-flight.from)*t
}
function markerMoving(tabs:Element|null){
  if(!tabs)return false
  // The WebGL lens continues to shine after arriving. Only wait for travel.
  if(!tabs.closest('.no-gl'))return tabs.hasAttribute('data-glass-traveling')
  return tabs.getAnimations({subtree:true}).some(a=>a instanceof CSSTransition &&
    a.transitionProperty==='transform' && (a.pending || a.playState==='running'))
}
function extend(trip:Trip,id:string,node:ReactNode,sequence:string[],preview:(key:string)=>ReactNode):Trip{
  const cells=trip.cells.slice()
  const from=sequence.indexOf(trip.id), to=sequence.indexOf(id)
  const step=to>from?1:-1
  const first=cells[0], last=cells[cells.length-1]
  // Keep every already visible panel in its existing slot on reversal.
  const edge=step===1?last:first
  let slot=edge.slot
  for(let i=from+step;step*(to-i)>=0;i+=step){
    const key=sequence[i]
    if(cells.some(c=>c.id===key))continue
    const content=key===id?node:preview(key)
    if(!content)continue
    slot+=step
    const scene={id:key,node:content,slot}
    if(step===1)cells.push(scene)
    else cells.unshift(scene)
  }
  return {id,cells}
}
export function Slide({id,sequence,children,inner=false,go,preview,marker}:{
  id:string,sequence:string[],children:ReactNode,inner?:boolean,go?:(key:string)=>void,
  preview:(key:string)=>ReactNode,marker:string
}){
  const [trip,setTrip]=useState<Trip>({id,cells:[{id,node:children,slot:0}]})
  const track=useRef<HTMLDivElement>(null)
  const running=useRef<Flight|null>(null)
  const shown=useRef(children)
  const displayed=useRef(new Set([id]))
  const offsets=useRef<Record<string,number>>({})
  const start=useRef<{x:number,y:number}|null>(null)

  useLayoutEffect(()=>{
    if(trip.id===id)shown.current=children
    else {
      const cells=trip.cells.map(c=>c.id===trip.id?{...c,node:shown.current}:c)
      setTrip(extend({id:trip.id,cells},id,children,sequence,preview))
    }
  },[id,trip,children])

  useLayoutEffect(()=>{
    const node=track.current!
    function cancel(){
      const active=running.current
      if(active){
        active.animation.onfinish=null
        active.animation.cancel()
        running.current=null
      }
    }
    if(trip.cells.length===1){
      // Release the old transform only after React has removed its neighbours.
      cancel()
      displayed.current=new Set([trip.id])
      node.style.removeProperty("transform")
      node.style.removeProperty("--stage-at")
      delete node.dataset.phase
      return
    }
    if(running.current)running.current.animation.onfinish=null
    const dest=trip.cells.find(c=>c.id===trip.id)!
    const tabs=inner?node.closest('main')?.querySelector(marker):node.closest('.workbench')?.querySelector(marker)
    const fresh=trip.cells.flatMap((c,i)=>{
      if(displayed.current.has(c.id))return []
      const el=node.children[i] as HTMLElement
      el.dataset.staging=''
      el.scrollTop=offsets.current[c.id]||0
      return [el]
    })
    node.dataset.phase='prepare'
    const align=()=>node.style.setProperty('--stage-at',position(running.current)*100+'%')
    align()
    const settle=()=>setTrip({id:dest.id,cells:[{...dest,slot:0}]})
    const translate=(x:number)=>'translate3d('+(-100*x)+'%,0,0)'
    function launch(){
      // Sample the compositor at handoff, even if a previous flight is still
      // running. No queued animations, accelerated catch-up or snap to a tab.
      const from=position(running.current), to=dest.slot
      cancel()
      for(const el of fresh)delete el.dataset.staging
      node.style.removeProperty('--stage-at')
      displayed.current=new Set(trip.cells.map(c=>c.id))
      const distance=Math.abs(to-from)
      if(distance<0.001){
        node.style.transform=translate(to)
        settle()
        return
      }
      node.dataset.phase='slide'
      const animation=node.animate([{transform:translate(from)},{transform:translate(to)}],{
        duration:Math.min(820,170+174*distance),
        easing:distance>1.2?'cubic-bezier(.32,.07,.28,1)':'cubic-bezier(.22,.67,.24,1)',fill:'both'
      })
      running.current={animation,from,to}
      animation.onfinish=settle
    }
    let frame=0, samples=0, stable=0, previous=0
    const prepare=(time:number)=>{
      if(running.current && fresh.length)align()
      // Let the lens effect and IntersectionObserver register before checking
      // arrival. The fallback pill is a CSS transition on ::before.
      const moving=markerMoving(tabs??null)
      // A long spring briefly crosses the arrival threshold, overshoots,
      // then settles. Count stable lens time using the engine's 30 Hz cap.
      if(moving)stable=0
      else if(previous)stable+=Math.min(1000/30,time-previous)
      previous=time
      const spring=tabs?.hasAttribute('data-glass-moving') && !tabs.closest('.no-gl')
      if(++samples<3 || moving || (spring && stable<72)){
        frame=requestAnimationFrame(prepare)
      }else launch()
    }
    if(matchMedia('(prefers-reduced-motion:reduce)').matches){
      for(const el of fresh)delete el.dataset.staging
      settle()
    }else frame=requestAnimationFrame(prepare)
    return ()=>cancelAnimationFrame(frame)
  },[trip])
  useLayoutEffect(()=>()=>{
    if(running.current){
      running.current.animation.onfinish=null
      running.current.animation.cancel()
    }
  },[])
  function scene(s:Scene){
    return <div key={s.id} data-section={inner?s.id:undefined} data-route={inner?undefined:s.id}
      className={inner?'pane':'route'} inert={s.id!==id || trip.cells.length>1} style={{left:s.slot*100+'%'}}
      onScroll={e=>{ offsets.current[s.id]=e.currentTarget.scrollTop }}>{s.id===id?children:s.node}</div>
  }
  return <div className={inner?'deck':'routes'} onTouchStart={e=>{
    if(!go)return
    const t=e.touches[0]
    start.current=e.touches.length===1 && !(e.target as Element).closest('input,button,select,[role=slider],.range,[data-glass-host]') ?
      {x:t.clientX,y:t.clientY}:null
  }} onTouchCancel={()=>{start.current=null}} onTouchEnd={e=>{
    const from=start.current
    start.current=null
    if(!from||!go)return
    const t=e.changedTouches[0],dx=t.clientX-from.x,dy=t.clientY-from.y
    if(Math.abs(dx)>65 && Math.abs(dx)>Math.abs(dy)*1.8){
      const dest=sequence[sequence.indexOf(id)-Math.sign(dx)]
      if(dest)go(dest)
    }
  }}>
    <div className="slide-track" ref={track}>
      {trip.cells.map(scene)}
    </div>
  </div>
}

function Entry({field,send}:{field:Control & {name:string},send:(value:string)=>void}){
  const [value,set]=useState('')
  return <GlassInput aria-label={field.label} placeholder={field.label} autoComplete="off"
    value={value} disabled={field.disabled} inputMode="numeric" maxLength={32}
    onValueChange={v=>{set(v);send(v)}}/>
}

function PageBody({route,page,host,color,webgl}:{
  route:string,page:Page,host:Commands,color:string,webgl:boolean
}){
  function draw(b:Block,i=0):ReactNode {
    const send=(verb:string,value='')=>{
      if('id' in b) host.interact(route,b.id,verb,value,()=>{})
    }
    const key='id' in b?b.id:i
    switch(b.kind) {
      case 'panel': case 'row': case 'column': case 'grid':
        return <div key={key} data-grow={b.grow} data-severity={b.severity}
          className={'work-'+b.kind}>{b.children.map(draw)}</div>
      case 'text':
        return <div key={key} className="work-copy" data-role={b.role} data-status={b.status}
          data-grow={b.grow}>{b.text}</div>
      case 'icon':return <Icon key={key} name={b.name}/>
      case 'rule':return <hr key={key}/>
      case 'progress':return <progress key={key} value={b.value} max={b.max}/>
      case 'field':return <Entry key={key} field={b} send={v=>send('input',v)}/>
      case 'button':return <GlassButton key={key} disabled={b.disabled} title={b.hint}
        aria-label={b.label||b.text} size={b.role==='link'?'sm':'md'} className={'work-button '+b.role}
        onClick={()=>send('press')}>{b.text}</GlassButton>
      case 'switch':return webgl?<Switch key={key} label={b.text} color={color} disabled={b.disabled}
        checked={b.checked} onChange={v=>send('switch',v?'1':'0')}/>:
        <label className="plain" key={key}><input type="checkbox" role="switch" disabled={b.disabled}
          checked={b.checked} onChange={e=>send('switch',e.target.checked?'1':'0')}/>{b.text}</label>
      case 'select':return <GlassSelect key={key} label={b.label||'选择项目'} disabled={b.disabled}
        value={String(b.value)} options={b.choices.map((label,j)=>({value:String(j),label}))}
        onValueChange={v=>v!=null && send('select',v)}/>
      case 'list':return <div className="work-list" key={key} aria-label={b.label||'诊断记录'}>
        {b.choices.map((c,j)=><button key={j} disabled={c.disabled||b.disabled} aria-pressed={j===b.value}
          onClick={()=>send(route==='history'?'select':'open',String(j))}
          onDoubleClick={()=>{if(route==='history')send('open',String(j))}}>{c.text}</button>)}
      </div>
    }
  }
  return <article className="work-body" key={page.stage}>
    <h1>{page.title}</h1><p>{page.detail}</p>
    {page.body && draw(page.body)}
  </article>
}

export function Workbench({shell,host,children,color,webgl,version,moduleContent}:{
  shell:Shell,host:Commands,children:ReactNode,color:string,webgl:boolean,version:string,moduleContent?:ReactNode
}){
  const {header,rail,route,account,page}=shell
  const middle=(key:string)=>{
    const body=shell.crossing[key]
    return body && <PageBody route={key} page={body} host={host} color={color} webgl={webgl}/>
  }
  const choose=(key:string)=>{if(key!==route)host.navigate(key)}
  function group(items:Choice[],vertical=false){
    const selected=items.findIndex(o=>o.value===route)
    return <div className={vertical?'shortcuts':'navigation'} style={{'--index':selected,'--count':items.length} as CSSProperties}>
      <GlassTabs className={'tabs '+(vertical?'side-tabs':'main-tabs')} aria-label={vertical?'快捷入口':'主导航'}
        orientation={vertical?'vertical':'horizontal'} size="lg" value={selected<0?null:route}
        options={vertical?items.map(o=>({...o,icon:<Icon name={o.value}/>})):items}
        onValueChange={choose}/>
    </div>
  }
  return <div className={'workbench'+(webgl?'':' no-gl')}>
    <div className="topbar">
      <div className="identity"><Icon name="logo"/>EveTech</div>
      {group(header)}
      <div className="utilities">
        {shell.capture && <GlassButton className="capture" icon={<Icon name="capture"/>} iconPosition="start"
          aria-label="截图问 AI" title="截图问 AI" onClick={()=>host.capture()}><span>截图问 AI</span></GlassButton>}
        <button className="account-copy" onClick={()=>choose('account')}><strong>{account[0]}</strong><small>{account[1]}</small></button>
        <GlassButton className="profile" onClick={()=>choose('account')} title={account[1]}
          aria-label={'账号与积分 · '+account[0]+' · '+account[1]}>{account[2]}</GlassButton>
      </div>
    </div>
    <div className="work-area">
      <aside><h2>快捷入口</h2>{group(rail,true)}
        <div className="local-info"><span/>本地检测 · 默认离线</div>
        <div className="version-info">版本 {version}</div></aside>
      <Slide id={route} sequence={order} preview={middle}
        marker={header.some(item=>item.value===route)?'.main-tabs':'.side-tabs'}>
        {route==='settings'?children:moduleContent ?? (page && <PageBody route={route} page={page} host={host} color={color} webgl={webgl}/>)}
      </Slide>
    </div>
  </div>
}
