import { useEffect, useLayoutEffect, useRef, useState, type CSSProperties, type ReactNode } from 'react'
import { createRoot } from 'react-dom/client'
import { GlassActionButton, GlassTabs, GlassButton } from '@/components/liquid-glass'
import { Checkbox } from '@/components/liquid-glass/controls/Checkbox'
import { RangeSlider } from '@/components/liquid-glass/controls/RangeSlider'
import { Switch } from '@/components/liquid-glass/controls/Switch'
import { GlassInput } from '@/components/liquid-glass/glass-input'
import { GlassSelect } from '@/components/liquid-glass/glass-select'
import { GlassSearch } from '@/components/liquid-glass/glass-search'
import { GlassDropdownMenu, GlassDropdownMenuContent, GlassDropdownMenuItem, GlassDropdownMenuTrigger } from '@/components/liquid-glass/glass-dropdown-menu'
import { createToaster, GlassToaster } from '@/components/liquid-glass/glass-toast'
import './src/styles.css'
import './controls.css'

const sections = [
  { value: 'appearance', label: '外观', keywords: ['主题', '配色', '经典', '玻璃'] },
  { value: 'monitor', label: '后台监视', keywords: ['开机', '音量', '内存', '媒体', '追踪', 'FFprobe', 'PPT'] },
  { value: 'goose', label: '桌鹅', keywords: ['键盘', 'Goose', '桌宠', '停步'] },
  { value: 'ai', label: 'AI 服务', keywords: ['Ollama', 'DeepSeek', '模型', '密钥'] },
  { value: 'wallpaper', label: '壁纸', keywords: ['Bing', 'Lively', '极光'] },
  { value: 'updates', label: '更新', keywords: ['版本', '升级', '安装'] },
]
const keys = sections.map(s => s.value)
const materials = [{value:'glass', label:'液态玻璃'}, {value:'classic', label:'经典'}]
const providers = [{value:'api', label:'自己的 API / DeepSeek'}, {value:'ollama', label:'本机 Ollama'}]
const searchLayers = [{value:'settings', label:'设置', items:sections}]
const webgl = !!document.createElement('canvas').getContext('webgl2')
type Option = {value:string, label:string}
type Palette = Record<string,string>
type Motion = {value:number, min:number, max:number, step:number, title:string, suffix:string}
type State = {
  section:string, version:string, location:string, theme:string, material:string, dark:boolean, palette:Palette,
  themes:(Option & {colors:Palette})[], monitor:boolean, etw:boolean, memory:boolean, threshold:number,
  startup:boolean, eventLog:string, path:string, detected:string, provider:string, url:string, model:string,
  ollama:string, ollamaModel:string, models:Option[], aiStatus:string, localStatus:string, readingModels:boolean,
  auto:boolean, updateLabel:string, updateStatus:string, updateAction:string, updating:boolean,
  goose:boolean, weekends:boolean, debug:boolean, keyboard:boolean, stock:boolean, folder:string,
  motion:Record<string,Motion>, gooseStatus:string, availability:string, motionStatus:string,
  installed:boolean, canInstall:boolean, installing:boolean, progress:number, total:number,
  wallpaperBusy:boolean, wallpaperStatus:string, bing:boolean,
}
type Result = (ok:boolean) => void
type Bridge = {
  ready:()=>void, painted:(theme:string)=>void, prepareSweep:()=>void, openSection:(section:string)=>void
  openExamples:()=>void, checkUpdates:()=>void, setMonitoring:(on:boolean)=>void
  action:(name:string, done:Result)=>void
  applyAppearance:(theme:string, material:string, x:number, y:number, done:Result)=>void
  saveMonitor:(threshold:number, etw:boolean, memory:boolean, path:string, startup:boolean, done:Result)=>void
  saveUpdates:(on:boolean, done:Result)=>void, saveBing:(on:boolean,done:Result)=>void
  saveAI:(provider:string,url:string,model:string,secret:string,address:string,local:string,done:Result)=>void
  refreshModels:(address:string)=>void
  saveGoose:(enabled:boolean,weekends:boolean,debug:boolean,keyboard:boolean,stock:boolean,
             motion:Record<string,number>,motionOnly:boolean,done:Result)=>void
}
type QtWindow = Window & {
  renderSettings?:(state:State)=>void
  qt?: {webChannelTransport:unknown}
  QWebChannel?: new (transport:unknown, ready:(channel:{objects:{settings:Bridge}})=>void)=>unknown
}

function Toggle({label, value, change, check=false, disabled=false, color}:{
  label:string, value:boolean, change:(value:boolean)=>void, check?:boolean, disabled?:boolean, color:string
}) {
  const Control = check ? Checkbox : Switch
  return webgl ? <Control label={label} checked={value} onChange={change} color={color} disabled={disabled}/> :
    <label className="plain"><input type="checkbox" role={check ? 'checkbox' : 'switch'} checked={value}
       onChange={e=>change(e.target.checked)} disabled={disabled}/> {label}</label>
}

function Slider({item, change, color}:{item:Motion, change:(n:number)=>void, color:string}) {
  const {value,min,max,step,title,suffix} = item
  return <div className="range">
    <div className="line"><span>{title}</span><output>{value}{suffix}</output></div>
    {webgl && min < max ? <RangeSlider label={title} min={min} max={max} step={step} value={value}
            onChange={v=>change(+v.toFixed(2))} showValue={false} color={color}/> :
      <input type="range" aria-label={title} min={min} max={max} step={step} value={value}
             onChange={e=>change(e.target.valueAsNumber)}/>}
  </div>
}

function Panel({title,children}:{title:string,children:ReactNode}) {
  return <section className="sheet"><h2>{title}</h2>{children}</section>
}

function Notice({text}:{text:string}) {
  return text ? <p role="status">{text}</p> : null
}

// A live colour proof, drawn from the five actual Qt palettes.
function Proof({theme, themes, select}:{theme:string, themes:State['themes'], select:(key:string)=>void}) {
  const item = themes.find(t=>t.value===theme) || themes[0]
  const p = item.colors
  return <div className="proof" style={{'--paper':p.rail,'--tone':p.accent,'--tint':p.selected,
    '--letter':p.ink,'--edge':p.edge,'--shine':p.panel} as CSSProperties}>
    <svg className="contours" viewBox="0 0 900 230" preserveAspectRatio="none" aria-hidden>
      <defs>
        <linearGradient id="silk" x1="0" y1="0" x2="1" y2="0.8">
          <stop stopColor="var(--shine)"/><stop offset=".48" stopColor="var(--edge)"/>
          <stop offset=".83" stopColor="var(--tone)" stopOpacity=".68"/><stop offset="1" stopColor="var(--paper)"/>
        </linearGradient>
      </defs>
      <path d="M240 244C430 211 470 34 655 97S882 133 935 -60V255Z" fill="url(#silk)"/>
      {Array.from({length:66},(_,i)=><path key={i} fill="none" stroke="var(--shine)" strokeWidth="1.15"
        opacity={.7-i*.007} d={`M${220+i*4} 245C${430+i*3} ${205+i*1.1} ${457+i*3} ${26+i*3.3} ${650+i*2} ${95+i*2.4}S${875+i*2} ${146-i*2.5} 952 ${-67+i*3}`}/>)}
      {Array.from({length:34},(_,i)=><path key={i} fill="none" stroke="var(--tone)" opacity=".17"
        d={`M${240+i*3} -30 C${430+i*3} ${45+i*5} ${540+i*5} ${311-i*3} ${815+i*4} -40`}/>)}
    </svg>
    <div className="proof-info">
      <span>主题预览</span><strong key={item.value}>{item.label}</strong>
      <div className="chips" role="group" aria-label="快速选择主题">
        {themes.map(t=><button key={t.value} className="chip" title={t.label} aria-label={t.label}
          aria-pressed={theme===t.value} onClick={()=>select(t.value)}
          style={{background:`linear-gradient(135deg,${t.colors.panel} 5%,${t.colors.edge} 50%,${t.colors.solid} 51%)`}}/>)}
      </div>
    </div>
    <div className="proof-lens" aria-hidden>Aa</div>
  </div>
}

// Retain only the departing and incoming views. A new navigation can interrupt either one.
function Deck({active, render, go}:{active:string, render:(key:string)=>ReactNode, go:(key:string)=>void}) {
  const [pages,setPages] = useState([active])
  const scroll = useRef<Record<string,number>>({})
  const deck = useRef<HTMLDivElement>(null)
  const start = useRef<{x:number,y:number}|null>(null)
  if (pages.at(-1) !== active) setPages([pages.at(-1)!, active])
  useLayoutEffect(()=>{
    const root = deck.current!
    const next = root.lastElementChild as HTMLElement
    next.scrollTop = scroll.current[active] || 0
    if (pages.length < 2) return
    const prev = root.firstElementChild as HTMLElement
    const sign = keys.indexOf(active) > keys.indexOf(pages[0]) ? 1 : -1
    const timing = {duration:matchMedia('(prefers-reduced-motion: reduce)').matches ? 1 : 370,
                    easing:'cubic-bezier(.22,.78,.2,1)',fill:'both' as const}
    const out = prev.animate([{transform:getComputedStyle(prev).transform},{transform:`translate3d(${-100*sign}%,0,0)`}],timing)
    const enter = next.animate([{transform:`translate3d(${100*sign}%,0,0)`},{transform:'translate3d(0,0,0)'}],timing)
    enter.onfinish = ()=>{ setPages([active]); enter.cancel(); out.cancel() }
    return ()=>{ enter.onfinish = null; out.cancel(); enter.cancel() }
  },[active])
  return <div ref={deck} className="deck" onTouchStart={e=>{
    const t = e.touches[0]
    start.current = e.touches.length===1 && !(e.target as Element).closest('input,button,select,[role=slider],.range,[data-glass-host]') ?
      {x:t.clientX,y:t.clientY}:null
  }} onTouchCancel={()=>{start.current=null}} onTouchEnd={e=>{
    const from=start.current
    start.current=null
    if (!from) return
    const t=e.changedTouches[0], dx=t.clientX-from.x, dy=t.clientY-from.y
    if(Math.abs(dx)>65 && Math.abs(dx)>Math.abs(dy)*1.8){
      const dest=keys[keys.indexOf(active)-Math.sign(dx)]
      if(dest) go(dest)
    }
  }}>
    {pages.map(key=><div key={key} className="pane" data-section={key} inert={key!==active}
      onScroll={e=>{scroll.current[key]=e.currentTarget.scrollTop}}>
      <div className="page-body">{render(key)}</div>
    </div>)}
  </div>
}

function Workspace({host}:{host:Bridge}) {
  const [source,setSource] = useState<State>()
  const [changes,edit] = useState<Partial<State>>({})
  const [secret,setSecret] = useState('')
  const [motion,setMotion] = useState<Record<string,number>>({})
  const [toast] = useState(()=>createToaster())
  useEffect(()=>{
    app.renderSettings=state=>{
      setSource(state)
      const root = document.documentElement
      root.dataset.theme = state.dark ? 'dark':'light'
      for (const [key,value] of Object.entries(state.palette)) root.style.setProperty('--ev-'+key,value)
      root.style.setProperty('--background',state.palette.bg)
      root.style.setProperty('--foreground',state.palette.ink)
    }
    host.ready()
  },[host])
  useLayoutEffect(()=>{
    if(!source) return
    const theme = source.theme
    const frame = requestAnimationFrame(()=>requestAnimationFrame(()=>host.painted(theme)))
    return ()=>cancelAnimationFrame(frame)
  },[source?.theme])
  if(!source) return null
  const s={...source,...changes}
  const accent = s.dark ? s.palette.accent : s.palette.solid
  const change = (draft:Partial<State>)=>edit(old=>({...old,...draft}))
  const forget = (...fields:(keyof State)[])=>edit(old=>{
    const next={...old}
    for(const key of fields) delete next[key]
    return next
  })
  const go = (key:string)=>{ if (keys.includes(key) && key!==s.section) host.openSection(key) }
  const pick = (theme:string)=>{host.prepareSweep(); change({theme})}
  const command = (key:string)=>host.action(key,ok=>{ if(!ok) toast('当前操作不可用') })
  const act = (key:string,title:string,disabled=false)=>
    <GlassButton disabled={disabled} onClick={()=>command(key)}>{title}</GlassButton>
  const field = (label:string, value:string, onValueChange:(v:string)=>void, placeholder='',password=false)=>
    <div className="field"><span>{label}</span><GlassInput className="w-full!" aria-label={label}
      value={value} type={password?'password':'text'} autoComplete="off" clearLabel="清空"
      onValueChange={onValueChange} placeholder={placeholder}/></div>
  const save = (title:string, run:(done:Result)=>void, success:()=>void, options:{disabled?:boolean,appearance?:boolean}={})=>
    <GlassActionButton data-apply-appearance={options.appearance || undefined}
      onAction={async()=>{
        if (!await new Promise<boolean>(run)) throw Error('保存失败')
        success()
        toast(options.appearance?'外观已保存':'设置已保存')
      }} disabled={options.disabled} pendingLabel="正在保存" successLabel="已保存" errorLabel="重试"
      resetAfter={1500} onActionError={()=>toast('未能保存，请检查设置')}>{title}</GlassActionButton>

  function render(key:string) {
    switch (key) {
      case 'appearance': return <>
        <Proof theme={s.theme} themes={s.themes} select={pick}/>
        <section className="sheet appearance">
          <div className="line options" onPointerDownCapture={()=>host.prepareSweep()}>
            <GlassSelect label="主题" className="flex-1 min-w-0" options={s.themes} value={s.theme}
                         onValueChange={v=>v && pick(v)}/>
            <GlassSelect label="控件样式" className="flex-1 min-w-0" options={materials} value={s.material}
                         onValueChange={v=>v && change({material:v})}/>
            {save('应用外观',done=>{
              const rect=document.querySelector('[data-apply-appearance]')!.getBoundingClientRect()
              host.applyAppearance(s.theme,s.material,Math.round(rect.left+rect.width/2),Math.round(rect.top+rect.height/2),done)
            },()=>forget('theme','material'),{appearance:true})}
          </div>
        </section>
        <div className="location"><span>诊断记录位置</span><code>{s.location}</code></div>
      </>
      case 'monitor': return <>
        <Panel title="课堂监视">
          <Toggle label="监视 PowerPoint" color={accent} value={s.monitor} change={v=>host.setMonitoring(v)}/>
          <Notice text={s.eventLog}/>
          <div className="line wrap">
            <Toggle label="短时追踪" color={accent} value={s.etw} change={etw=>change({etw})} check/>
            <Toggle label="内存提醒" color={accent} value={s.memory} change={memory=>change({memory})} check/>
          </div>
          <p>仅在确认播放异常时追踪 PowerPoint，最长 8 秒。诊断证据保存在本机。</p>
          <Slider item={{title:'低音量提醒阈值',min:5,max:80,step:1,value:s.threshold,suffix:'%'}}
                  change={threshold=>change({threshold})} color={accent}/>
          <Toggle label="登录 Windows 后自动启动 EveTech" color={accent} value={s.startup} change={startup=>change({startup})}/>
        </Panel>
        <Panel title="媒体检测">
          <div className="line options">
            {field('FFprobe 路径',s.path,path=>change({path}),'留空时自动查找')}
            <GlassButton onClick={()=>host.action('ffprobe',ok=>{if(ok)forget('path')})}>选择文件</GlassButton>
          </div>
          <Notice text={s.detected}/>
          <div className="actions">{save('保存监视设置',
            done=>host.saveMonitor(s.threshold,s.etw,s.memory,s.path,s.startup,done),
            ()=>forget('threshold','etw','memory','startup','path'))}</div>
        </Panel>
      </>
      case 'goose': {
        const values = Object.fromEntries(Object.entries(s.motion).map(([k,item])=>[k,motion[k]??item.value]))
        const minKey='desktop_goose_rest_min_ms', maxKey='desktop_goose_rest_max_ms'
        values[maxKey] = Math.max(values[minKey],values[maxKey])
        const store = (only:boolean)=>save(only?'应用停步参数':'保存桌鹅设置',
          done=>host.saveGoose(s.goose,s.weekends,s.debug,s.keyboard,s.stock,values,only,done),
          ()=>{setMotion({});forget('stock');if(!only)forget('weekends','debug','keyboard','goose')},
          {disabled:!s.installed})
        return <>
          <Panel title="Desktop Goose">
            <Notice text={s.availability}/>
            {s.folder && <code>{s.folder}</code>}
            <div className="line wrap">{act('choose','选择文件夹',!s.canInstall)}{act('download','一键下载安装',!s.canInstall)}
              {act('import','导入 ZIP',!s.canInstall)}{act('gooseSite','官方下载页面')}</div>
            {s.installing && <progress value={s.total>0?s.progress:undefined} max={s.total||1}/>}
            <p>首次启用时，请核对桌鹅的模块加载提示，只允许信任的安装包。</p>
            <Notice text={s.gooseStatus}/>
          </Panel>
          <Panel title="课堂行为">
            <Toggle label="启用桌鹅" color={accent} value={s.goose} change={goose=>change({goose})} disabled={!s.installed}/>
            <Toggle label="周末也按课程表外出" color={accent} value={s.weekends} change={weekends=>change({weekends})} disabled={!s.installed}/>
            <Toggle label="调试模式 · 忽略课程表" color={accent} value={s.debug} change={debug=>change({debug})} disabled={!s.installed}/>
            <Toggle label="编辑文字时弹出触摸键盘" color={accent} value={s.keyboard} change={keyboard=>change({keyboard})} disabled={!s.installed}/>
            <div className="line wrap">{act('preview','预览桌鹅',!s.installed)}
              <GlassButton onClick={()=>go('ai')}>AI 服务设置</GlassButton>{store(false)}</div>
          </Panel>
          <Panel title="停步与驻足">
            <Toggle label="使用原版停步" color={accent} value={s.stock} change={stock=>change({stock})} disabled={!s.installed}/>
            <div className="grid-2" inert={s.stock || !s.installed}>
              {Object.entries(s.motion).map(([k,m])=><Slider key={k} color={accent}
                item={{...m,value:values[k],min:k===maxKey?values[minKey]:m.min}}
                change={v=>setMotion(old=>({...old,[k]:v}))}/>)}
            </div>
            <div className="line wrap">{store(true)}<Notice text={s.motionStatus}/></div>
          </Panel>
        </>
      }
      case 'ai': return <Panel title="AI 服务">
        <GlassSelect label="服务来源" options={providers} value={s.provider} className="w-full!"
          onValueChange={v=>v&&change({provider:v})}/>
        {s.provider==='ollama' ? <>
          {field('Ollama 本机地址',s.ollama,ollama=>change({ollama}))}
          <div className="line options">
            <GlassSelect label="本机模型" placeholder="请选择模型" options={s.models} className="flex-1 min-w-0"
              value={s.ollamaModel||null} onValueChange={v=>v&&change({ollamaModel:v})}/>
            <GlassButton disabled={s.readingModels} onClick={()=>{forget('ollamaModel');host.refreshModels(s.ollama)}}>
              {s.readingModels?'读取中…':'刷新模型'}</GlassButton>
          </div>
          <Notice text={s.localStatus}/>
        </> : <>
          {field('Chat Completions 请求地址',s.url,url=>change({url}),'https://服务地址/v1/chat/completions')}
          {field('模型名称',s.model,model=>change({model}),'服务提供的模型标识')}
          {field('API 密钥',secret,setSecret,'仅本次运行使用，也可通过 EVETECH_AI_KEY 提供',true)}
        </>}
        <Notice text={s.aiStatus}/>
        <div className="actions">{save('保存 AI 设置',
          done=>host.saveAI(s.provider,s.url,s.model,secret,s.ollama,s.ollamaModel,done),
          ()=>forget('provider','url','model','ollama','ollamaModel'))}</div>
      </Panel>
      case 'wallpaper': return <>
        <Panel title="极光天幕 2.3">
          <p>使用 Lively 播放内置动态壁纸。可在 Lively 性能设置里启用全屏暂停。</p>
          <div className="line wrap">{act('aurora','应用极光',s.wallpaperBusy)}{act('lively','打开 Lively',s.wallpaperBusy)}
            {act('export','导出壁纸 ZIP')}{act('livelySite','Lively 官网')}</div>
        </Panel>
        <Panel title="Bing 每日壁纸">
          <p>由微软的 Bing 壁纸应用每日更换。显示每日图片前可在 Lively 暂停动态壁纸。</p>
          <div className="line wrap">{act('bing','启动 Bing 壁纸',s.wallpaperBusy)}{act('bingSite','微软官方下载')}
            {act('spotlight','Windows 聚焦设置')}</div>
          <Toggle label="随 EveTech 登录启动 Bing 壁纸" value={s.bing} color={accent}
            change={v=>host.saveBing(v,ok=>{if(!ok) toast('登录设置保存失败')})}/>
        </Panel>
        <Notice text={s.wallpaperStatus}/>
      </>
      case 'updates': return <Panel title={'EveTech  '+s.version}>
        <Notice text={s.updateLabel}/>
        <div className="line wrap">{act('check',s.updateAction,s.updating)}{act('local','从文件更新…',s.updating)}</div>
        <Notice text={s.updateStatus}/>
        <Toggle label="启动时自动检查更新（每天一次）" color={accent} value={s.auto}
          change={v=>host.saveUpdates(v,ok=>toast(ok?'更新偏好已保存':'保存失败'))}/>
      </Panel>
    }
  }
  return <main>
    <header>
      <div className="line titlebar"><h1>设置</h1>
        <GlassSearch label="搜索设置" placeholder="搜索设置" layers={searchLayers} limit={4}
          className="search" onAction={item=>go(item.value)}/>
        <GlassDropdownMenu>
          <GlassDropdownMenuTrigger>更多操作</GlassDropdownMenuTrigger>
          <GlassDropdownMenuContent>
            <GlassDropdownMenuItem onSelect={()=>host.checkUpdates()}>检查更新</GlassDropdownMenuItem>
            <GlassDropdownMenuItem onSelect={()=>host.openExamples()}>交互效果示例</GlassDropdownMenuItem>
          </GlassDropdownMenuContent>
        </GlassDropdownMenu>
      </div>
      <GlassTabs aria-label="设置分区" className="tabs" size="lg" value={s.section} options={sections} onValueChange={go}/>
    </header>
    <Deck active={s.section} render={render} go={go}/>
    <GlassToaster toaster={toast} title="设置通知"/>
  </main>
}

const app = window as QtWindow
if(app.qt && app.QWebChannel) new app.QWebChannel(app.qt.webChannelTransport,channel=>{
  createRoot(document.getElementById('root')!).render(<Workspace host={channel.objects.settings}/>)
})
