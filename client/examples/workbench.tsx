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
export type Shell = {route:string,header:Choice[],rail:Choice[],account:string[],capture:boolean,page?:Page}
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

// Both surfaces ride one composited track. Keep its final transform in force
// through React's removal of the outgoing node, even if another tab was clicked.
type Scene = {id:string,node:ReactNode}
type Trip = {id:string,previous?:Scene,direction:number}
export function Slide({id,sequence,children,inner=false,go}:{
  id:string,sequence:string[],children:ReactNode,inner?:boolean,go?:(key:string)=>void
}){
  const [trip,setTrip]=useState<Trip>({id,direction:0})
  const track=useRef<HTMLDivElement>(null)
  const shown=useRef<Scene>({id,node:children})
  const running=useRef<Animation|null>(null)
  const offsets=useRef<Record<string,number>>({})
  const start=useRef<{x:number,y:number}|null>(null)
  useLayoutEffect(()=>{
    if(trip.id===id) {
      shown.current={id,node:children}
    } else if(trip.previous) {
      // Coalesce bursts. No torn-down half-page between rapid selections.
      running.current?.updatePlaybackRate(2.6)
    } else {
      const direction=sequence.indexOf(id)>sequence.indexOf(trip.id)?1:-1
      setTrip({id,previous:shown.current,direction})
    }
  },[id,trip,children])
  useLayoutEffect(()=>{
    const node=track.current!
    const dest=node.lastElementChild as HTMLElement
    dest.scrollTop=offsets.current[trip.id]||0
    if(!trip.previous) return
    const animation=node.animate([{transform:'translate3d(0,0,0)'},
      {transform:'translate3d('+(-100*trip.direction)+'%,0,0)'}],
      {duration:matchMedia('(prefers-reduced-motion:reduce)').matches?1:350,
        easing:'cubic-bezier(.22,.76,.22,1)',fill:'both'})
    running.current=animation
    animation.onfinish=()=>setTrip({id:trip.id,direction:0})
    return ()=>{
      animation.onfinish=null
      animation.cancel()
      running.current=null
    }
  },[trip])
  function scene(s:Scene,offset:number){
    return <div key={s.id} data-section={inner?s.id:undefined} data-route={inner?undefined:s.id}
      className={inner?'pane':'route'} inert={s.id!==id || trip.id!==id} style={{left:offset*100+'%'}}
      onScroll={e=>{ offsets.current[s.id]=e.currentTarget.scrollTop }}>{s.node}</div>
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
      {trip.previous && scene(trip.previous,0)}
      {scene(id===trip.id?{id,node:children}:shown.current,trip.direction)}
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
      <Slide id={route} sequence={order}>
        {route==='settings'?children:moduleContent ?? (page && <PageBody route={route} page={page} host={host} color={color} webgl={webgl}/>)}
      </Slide>
    </div>
  </div>
}
