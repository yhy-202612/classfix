import { useLayoutEffect, useRef, useState, type CSSProperties, type ReactNode } from 'react'
import { GlassButton, GlassTabs } from '@/components/liquid-glass'
import { GlassInput } from '@/components/liquid-glass/glass-input'
import { GlassSelect } from '@/components/liquid-glass/glass-select'
import { RangeSlider } from '@/components/liquid-glass/controls/RangeSlider'
import { Switch } from '@/components/liquid-glass/controls/Switch'
import './workbench.css'

type Choice = {value: string, label: string}
type Item = {text: string, disabled: boolean}
type Group = {kind:'column'|'row'|'grid'|'panel'|'wallpaper-details'|'wallpaper-tile'|'wallpaper-online', children:Block[], severity?:string, previewGrid?:boolean, positions?:{row:number,column:number}[]}
type Control = {id:string, label:string, disabled:boolean, hint:string}
type Fader = Control & {kind:'fader',min:number,max:number,value:number,hz?:number}
type ResponseData = {kind:'response',values:number[],low:number,high:number}
type ImageData = {kind:'image',data:string,mime?:string,width:number,height:number}
type Block = {grow?:boolean} & (Group | ResponseData | ImageData | Fader | {kind:'curve',bands:Fader[]} | {kind:'text', role:string, text:string, status?:string} |
  {kind:'icon',name:string} | {kind:'rule'} | {kind:'progress',value:number,max:number,label?:string} | (Control & (
  {kind:'button',role:string,text:string} | {kind:'switch',text:string,checked:boolean} |
  {kind:'select',value:number,choices:string[]} | {kind:'list',value:number,choices:Item[]} |
  {kind:'field',name:string})))
type Page = {title:string, detail:string, body:Block|null, stage:number}
export type Shell = {route:string,header:Choice[],rail:Choice[],account:string[],capture:boolean,page?:Page,crossing:Record<string,Page>}
export type Commands = {
  navigate:(route:string)=>void, capture:()=>void,
  interact:(route:string,id:string,verb:string,value:string,done:(ok:boolean)=>void)=>void
}
const order = ['settings','modules','home','history','aid','video','repairs','audio','check','ppt_track','goose','wallpaper','transfer','account']
const glyphs:Record<string,string>={
  logo:'M3 5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2v11H3zM8 21h8m-4-5v5M6 10h3l2-4 2 7 2-4h3',
  aid:'M13 2 3 14h8l-1 8 11-12h-8z',video:'M3 5h18v14H3zM10 9l5 3-5 3z',
  repairs:'M21.6 6.4a6 6 0 0 1-7.8 7.8l-7.4 7.3a2.8 2.8 0 0 1-4-4l7.4-7.3a6 6 0 0 1 7.8-7.8L14 6l4 4z',
  audio:'M3 9h4l5-4v14l-5-4H3zM16 8a6 6 0 0 1 0 8m3-11a10 10 0 0 1 0 14',
  check:'M8 5H4v16h16V5h-4M8 3h8v4H8zm0 10 3 3 5-5',
  ppt_track:'M3 4h18v12H3zM12 16v5M8 21h8M11 7l4 3-4 3z',
  wallpaper:'M3 5h18v14H3zm0 10 5-5 5 5 3-3 5 5M16 8h.2',
  transfer:'M3 7h17l-4-4m5 14H4l4 4M4 7v4m16 2v4',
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
  // A new host module can arrive before its animation order is bundled.
  // Show its controls immediately instead of leaving the last route inert.
  if(from<0 || to<0)return {id,cells:[{id,node,slot:0}]}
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
  const [value,set]=useState(field.value ?? '')
  return <GlassInput aria-label={field.label} placeholder={field.label} autoComplete="off"
    value={value} disabled={field.disabled} maxLength={field.numeric ? 12 : 260}
    onValueChange={v=>{set(v);send(v)}}/>
}

// Keep the moving handle on the compositor side of the Qt bridge while dragging.
// Only the final half-decibel step is committed on release.
function Curve({bands,commit}:{bands:Fader[],commit:(item:Fader,n:number)=>void}){
  const [drag,setDrag]=useState<{id:string,value:number}|null>(null)
  const active=useRef<string|null>(null)
  useLayoutEffect(()=>{
    if(drag && !active.current)setDrag(null)
  },[bands])
  const values=bands.map(b=>drag?.id===b.id?drag.value:b.value)
  const x=(i:number)=>(i+.5)*100
  const y=(v:number)=>24-v
  let trace='M'+x(0)+' '+y(values[0])
  for(let i=1;i<values.length;i++){
    const middle=i*100
    trace+=' C'+middle+' '+y(values[i-1])+' '+middle+' '+y(values[i])+' '+x(i)+' '+y(values[i])
  }
  function send(b:Fader,n:number){
    active.current=null
    setDrag(n===b.value?null:{id:b.id,value:n})
    commit(b,n)
  }
  const signed=(n:number)=>(n>0?'+':'')+n
  return <div className="eq-curve">
    <div className="eq-axis"><span>dB</span>{[12,6,0,-6,-12].map(n=><span key={n}>{signed(n)}</span>)}<span>Hz</span></div>
    <div className="eq-plot">
      <svg aria-hidden="true" preserveAspectRatio="none" viewBox="0 0 1200 48">
        {[0,12,24,36,48].map(v=><line key={v} x1="0" x2="1200" y1={v} y2={v} strokeDasharray={v===24?'none':'3 5'}/>)}
        <path d={trace+' V48 H50Z'} className="eq-area"/>
        <path d={trace} className="eq-line"/>
      </svg>
      {bands.map((b,i)=><div key={i} className="eq-band" aria-disabled={b.disabled}>
        <span>{signed(values[i]/2)}</span>
        <input type="range" aria-label={b.label} aria-valuetext={values[i]/2+' dB'} min={b.min} max={b.max}
          step={1} value={values[i]} title={b.hint} disabled={b.disabled}
          onPointerDown={e=>{active.current=b.id;e.currentTarget.setPointerCapture(e.pointerId)}}
          onChange={e=>{
            const v=e.target.valueAsNumber
            if(active.current===b.id)setDrag({id:b.id,value:v})
            else send(b,v)
          }}
          onLostPointerCapture={e=>{if(active.current===b.id)send(b,e.currentTarget.valueAsNumber)}}
          onDoubleClick={()=>send(b,0)}/>
        <i style={{top:y(values[i])/48*100+'%'}}/>
        <small>{(b.hz??0)>=1000?(b.hz??0)/1000+'k':b.hz}</small>
      </div>)}
    </div>
  </div>
}

function FrequencyResponse({data}:{data:ResponseData}){
  const [cursor,inspect]=useState<number|null>(null)
  const {values,low,high}=data
  const end=values.length-1
  const y=(v:number)=>100*(high-v)/(high-low)
  const x=(hz:number)=>Math.log10(hz/20)*100/3
  const at=cursor??values.indexOf(Math.max(...values))
  const hz=Math.round(20*1000**(at/end))
  const ticks=Array.from({length:(high-low)/6+1},(_,i)=>low+6*i)
    .filter(n=>high-low<=36||n%12===0||n===low||n===high)
  const line=values.map((v,i)=>(i?'L':'M')+(100*i/end)+' '+y(v)).join(' ')
  function move(target:HTMLDivElement,clientX:number){
    const bounds=target.getBoundingClientRect()
    inspect(Math.round(end*Math.max(0,Math.min(1,(clientX-bounds.left)/bounds.width))))
  }
  return <div className="eq-response" role="slider" aria-label="频响预估" tabIndex={0}
    aria-valuemin={20} aria-valuemax={20000} aria-valuenow={hz} aria-valuetext={hz+' Hz, '+values[at]+' dB'}
    onPointerMove={e=>move(e.currentTarget,e.clientX)}
    onPointerDown={e=>{e.currentTarget.setPointerCapture(e.pointerId);move(e.currentTarget,e.clientX)}}
    onPointerLeave={e=>{if(e.pointerType==='mouse')inspect(null)}} onBlur={()=>inspect(null)}
    onKeyDown={e=>{
      if(e.key==='ArrowLeft'||e.key==='ArrowRight'){
        inspect(Math.max(0,Math.min(end,at+(e.key==='ArrowLeft'?-1:1))))
        e.preventDefault()
      }
    }}>
    <output>{cursor===null?'峰值　':''}{hz} Hz　{values[at]>0?'+':''}{values[at].toFixed(2)} dB</output>
    <span>dB</span>
    {ticks.map(v=><div key={v} className="eq-db" style={{top:y(v)+'%'}} data-zero={v===0}><span>{v>0?'+':''}{v}</span></div>)}
    {[20,50,100,200,500,1000,2000,5000,10000,20000].map(v=>
      <div key={v} className="eq-hz" style={{left:x(v)+'%'}}><span>{v<1000?v:v/1000+'k'}</span></div>)}
    <svg preserveAspectRatio="none" viewBox="0 0 100 100" aria-hidden="true">
      <path d={line+' V'+y(0)+' H0Z'} className="eq-area"/>
      <path d={line} className="eq-line" vectorEffect="non-scaling-stroke"/>
    </svg>
    <div className="eq-cursor" style={{left:(at/end*100)+'%'}}><i style={{top:y(values[at])+'%'}}/></div>
  </div>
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
        if (b.kind === 'grid' && b.previewGrid)
          return <div key={key} className="wallpaper-preview-grid">{b.children.map(draw)}</div>
        return <div key={key} data-grow={b.grow} data-severity={b.severity}
          className={'work-'+b.kind}>{b.children.map(draw)}</div>
      case 'wallpaper-details':
        return <div key={key} className="wallpaper-details">{b.children.map(draw)}</div>
      case 'wallpaper-online':
        return <div key={key} className="wallpaper-online">{b.children.map(draw)}</div>
      case 'wallpaper-tile':
        return <div key={key} className="wallpaper-preview-tile">{b.children.map(draw)}</div>
      case 'image':
        return b.data ? <img key={key} className="wallpaper-preview-image" alt="壁纸预览"
          src={`data:${b.mime||'image/png'};base64,${b.data}`} /> :
          <div key={key} className="wallpaper-preview-image wallpaper-preview-empty">暂无预览</div>
      case 'text':
        return <div key={key} className="work-copy" data-role={b.role} data-status={b.status}
          data-grow={b.grow}>{b.text}</div>
      case 'icon':return <Icon key={key} name={b.name}/>
      case 'rule':return <hr key={key}/>
      case 'progress': {
        const indeterminate = b.max <= 0
        return <progress key={key} aria-label={b.label || '进度'}
          value={indeterminate ? undefined : b.value} max={indeterminate ? undefined : b.max}/>
      }
      case 'response':return <FrequencyResponse key={key} data={b}/>
      case 'curve':return <Curve key={key} bands={b.bands} commit={(item,n)=>host.interact(route,item.id,'adjust',String(n),()=>{})}/>
      case 'fader':return <div className="range eq-range" key={key} inert={b.disabled} aria-disabled={b.disabled}>
        {webgl ? <RangeSlider label={b.label} min={b.min} max={b.max} step={1}
          value={b.value} color={color} showValue={false} onChange={n=>send('adjust',String(Math.round(n)))}/> :
          <input type="range" aria-label={b.label} disabled={b.disabled} min={b.min} max={b.max}
            value={b.value} onChange={e=>send('adjust',e.target.value)}/>}
        </div>
      case 'field':return <Entry key={key} field={b} send={v=>send('input',v)}/>
      case 'button':return <GlassButton key={key} disabled={b.disabled} title={b.hint}
        aria-label={b.label||b.text} size={b.role==='link'?'sm':'md'} className={'work-button '+b.role}
        onClick={()=>send('press')}>{b.text}</GlassButton>
      case 'switch':return webgl?<Switch key={key} label={b.text} color={color} disabled={b.disabled}
        checked={b.checked} onChange={v=>send('switch',v?'1':'0')}/>:
        <label className="plain" key={key}><input type="checkbox" role="switch" disabled={b.disabled}
          checked={b.checked} onChange={e=>send('switch',e.target.checked?'1':'0')}/>{b.text}</label>
      case 'select':return <GlassSelect key={key} label={b.label||'选择项目'} disabled={b.disabled}
        className={route==='audio'?(b.grow?'eq-device eq-select':'eq-select'):''}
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

export function Workbench({shell,host,children,color,webgl,version}:{
  shell:Shell,host:Commands,children:ReactNode,color:string,webgl:boolean,version:string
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
        {route==='settings'?children:page && <PageBody route={route} page={page} host={host} color={color} webgl={webgl}/>}
      </Slide>
    </div>
  </div>
}
