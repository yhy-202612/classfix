import { useEffect, useLayoutEffect, useState, type CSSProperties, type ReactNode } from 'react'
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
import {setGlassTempo} from '@/components/liquid-glass/engine'
import './src/styles.css'
import './controls.css'
import { Slide, Workbench, type Shell, type Commands } from './workbench'

setGlassTempo('quick')

const sections = [
  { value: 'appearance', label: '外观', keywords: ['主题', '配色', '经典', '玻璃'] },
  { value: 'monitor', label: '后台监视', keywords: ['弹窗', '报错', '停留', '时长', '打开失败', '开机', '音量', '内存', '键盘', '媒体', '追踪', 'FFprobe', 'PPT'] },
  { value: 'ai', label: 'AI 服务', keywords: ['Ollama', 'DeepSeek', 'MiniMax', 'API', '模型', '密钥'] },
  { value: 'updates', label: '更新', keywords: ['版本', '升级', '安装'] },
]
const keys = sections.map(s => s.value)
const materials = [{value:'glass', label:'液态玻璃'}, {value:'classic', label:'经典'}]
const searchLayers = [{value:'settings', label:'设置', items:sections}]
// WebView2 may bring its GPU process up a moment after the document runs, so a
// single early probe would downgrade the whole UI to the flat fallback. Probe
// again for a short while before settling.
let webglAvailable = !!document.createElement('canvas').getContext('webgl2')

function useWebgl() {
  const [ready, setReady] = useState(webglAvailable)
  useEffect(() => {
    if (ready) return
    let tries = 0
    const timer = window.setInterval(() => {
      tries += 1
      if (document.createElement('canvas').getContext('webgl2')) {
        webglAvailable = true
        setReady(true)
        window.clearInterval(timer)
      } else if (tries > 20) {
        window.clearInterval(timer)
      }
    }, 100)
    return () => window.clearInterval(timer)
  }, [ready])
  return ready
}
type Option = {value:string, label:string}
type Palette = Record<string,string>
type Motion = {value:number, min:number, max:number, step:number, title:string, suffix:string}
type State = {
  presets:(Option & {url:string,model:string})[], workspace:Shell,
  section:string, version:string, location:string, theme:string, material:string, dark:boolean, palette:Palette,
  themes:(Option & {colors:Palette})[], monitor:boolean, etw:boolean, memory:boolean, threshold:number,
  popupSeconds:number, popupMin:number, popupMax:number,
  startup:boolean, eventLog:string, path:string, detected:string, provider:string, url:string, model:string,
  ollama:string, ollamaModel:string, models:Option[], aiStatus:string, localStatus:string, readingModels:boolean,
  auto:boolean, updateLabel:string, updateStatus:string, updateAction:string, updating:boolean,
  updateDownloading:boolean, updateProgress:number, updateProgressMax:number,
  goose:boolean, weekends:boolean, debug:boolean, keyboard:boolean, stock:boolean, folder:string,
  motion:Record<string,Motion>, gooseStatus:string, availability:string, motionStatus:string,
  installed:boolean, canInstall:boolean, installing:boolean, progress:number, total:number,
  wallpaperBusy:boolean, wallpaperStatus:string, bing:boolean,
}
type Result = (ok:boolean) => void
type Bridge = Commands & {
  ready:()=>void, painted:(theme:string)=>void, prepareSweep:()=>void, openSection:(section:string)=>void
  openExamples:()=>void, checkUpdates:()=>void, setMonitoring:(on:boolean)=>void
  action:(name:string, done:Result)=>void
  applyAppearance:(theme:string, material:string, x:number, y:number, done:Result)=>void
  saveMonitor:(threshold:number, etw:boolean, memory:boolean, path:string, startup:boolean, seconds:number, done:Result)=>void
  saveKeyboard:(enabled:boolean, done:Result)=>void
  saveMemory:(enabled:boolean, done:Result)=>void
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
  return webglAvailable ? <Control label={label} checked={value} onChange={change} color={color} disabled={disabled}/> :
    <label className="plain"><input type="checkbox" role={check ? 'checkbox' : 'switch'} checked={value}
       onChange={e=>change(e.target.checked)} disabled={disabled}/> {label}</label>
}

function Slider({item, change, color}:{item:Motion, change:(n:number)=>void, color:string}) {
  const {value,min,max,step,title,suffix} = item
  return <div className="range">
    <div className="line"><span>{title}</span><output>{value}{suffix}</output></div>
    {webglAvailable && min < max ? <RangeSlider label={title} min={min} max={max} step={step} value={value}
            onChange={v=>change(+v.toFixed(2))} showValue={false} color={color}/> :
      <input type="range" aria-label={title} min={min} max={max} step={step} value={value}
             onChange={e=>change(e.target.valueAsNumber)}/>}
  </div>
}

function Panel({title,children}:{title:string,children:ReactNode}) {
  return <section className="sheet"><h2>{title}</h2>{children}</section>
}

function Notice({text,live=true}:{text:string,live?:boolean}) {
  return text ? <p role={live ? 'status' : undefined}>{text}</p> : null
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

function Workspace({host}:{host:Bridge}) {
  const webgl = useWebgl()
  const [source,setSource] = useState<State>()
  const [changes,edit] = useState<Partial<State>>({})
  const [secret,setSecret] = useState('')
  const [motion,setMotion] = useState<Record<string,number>>({})
  const [toast] = useState(()=>createToaster())
  useEffect(()=>{
    hostWindow.renderSettings=state=>{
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
      case 'appearance': return <Panel title="外观与数据">
        <Proof theme={s.theme} themes={s.themes} select={pick}/>
        <div className="line options">
            <GlassSelect label="主题" className="flex-1 min-w-0" options={s.themes} value={s.theme}
                         onValueChange={v=>v && pick(v)}/>
            <GlassSelect label="控件样式" className="flex-1 min-w-0" options={materials} value={s.material}
                         onValueChange={v=>v && change({material:v})}/>
            {save('应用外观',done=>{
              const rect=document.querySelector('[data-apply-appearance]')!.getBoundingClientRect()
              host.applyAppearance(s.theme,s.material,Math.round(rect.left+rect.width/2),Math.round(rect.top+rect.height/2),done)
            },()=>forget('theme','material'),{appearance:true})}
        </div>
        <div className="location"><span>诊断记录位置</span><code>{s.location}</code></div>
      </Panel>
      case 'monitor': return <>
        <Panel title="后台监视">
          <Toggle label="监视 PowerPoint" color={accent} value={s.monitor} change={v=>host.setMonitoring(v)}/>
          <Notice text={s.eventLog}/>
          <div className="line wrap">
            <Toggle label="短时追踪" color={accent} value={s.etw} change={etw=>change({etw})} check/>
            <Toggle label="系统内存持续偏高时提醒" color={accent} value={s.memory}
              change={v=>host.saveMemory(v,ok=>toast(ok?'内存提醒设置已保存':'保存失败'))} check/>
          </div>
          <Toggle label="编辑文字时弹出触控键盘" color={accent} value={s.keyboard}
            change={v=>host.saveKeyboard(v,ok=>toast(ok?'触控键盘设置已保存':'保存失败'))}/>
          <p>仅在确认播放异常时追踪 PowerPoint，最长 8 秒。诊断证据保存在本机。</p>
          <Slider item={{title:'低音量提醒阈值',min:5,max:80,step:1,value:s.threshold,suffix:'%'}}
                  change={threshold=>change({threshold})} color={accent}/>
          <Slider item={{title:'报错弹窗停留时间',min:s.popupMin,max:s.popupMax,step:1,value:s.popupSeconds,suffix:' 秒'}}
                  change={popupSeconds=>change({popupSeconds})} color={accent}/>
          <p>后台监视也会检查课件打开失败的报错。鼠标移入报错弹窗可暂停计时。</p>
          <Toggle label="登录 Windows 后自动启动 EveTech" color={accent} value={s.startup} change={startup=>change({startup})}/>
        </Panel>
        <Panel title="媒体检测">
          <div className="line options">
            {field('FFprobe 路径',s.path,path=>change({path}),'留空时自动查找')}
            <GlassButton onClick={()=>host.action('ffprobe',ok=>{if(ok)forget('path')})}>选择文件</GlassButton>
          </div>
          <Notice text={s.detected}/>
          <div className="actions">{save('保存监视设置',
            done=>host.saveMonitor(s.threshold,s.etw,s.memory,s.path,s.startup,s.popupSeconds,done),
            ()=>forget('threshold','popupSeconds','etw','memory','startup','path'))}</div>
        </Panel>
      </>
      case 'ai': return <Panel title="AI 服务">
        <GlassSelect label="服务提供方" options={s.presets} value={s.provider}
          onValueChange={provider=>{
            const preset=s.presets.find(p=>p.value===provider)
            if(!preset || provider===s.provider) return
            setSecret('')
            const base=source.provider===provider ? source : preset
            change(provider==='ollama'?{provider}:{provider,url:base.url,model:base.model})
          }}/>
        {s.provider === 'ollama' ? <>
          {field('Ollama 本机地址',s.ollama,ollama=>change({ollama}),'http://127.0.0.1:11434')}
          <div className="line wrap">
            <GlassSelect label="本机模型" options={s.models} value={s.ollamaModel}
              onValueChange={ollamaModel=>change({ollamaModel})}/>
            <GlassButton disabled={s.readingModels} onClick={()=>host.refreshModels(s.ollama)}>刷新模型</GlassButton>
          </div>
          <Notice text={s.localStatus}/>
        </> : <>
          {field('API 地址',s.url,url=>{setSecret('');change({url})},'https://服务地址/v1/chat/completions')}
          {field('模型名称',s.model,model=>change({model}))}
          {field('API 密钥',secret,setSecret,s.provider==='deepseek'?'输入 API 密钥，专用版可直接输入六位快捷码':'本次运行有效，同一地址留空保留密钥',true)}
          <p>支持 Chat Completions、Responses 和 Messages。换地址请重新填写密钥。</p>
        </>}
        <Notice text={s.aiStatus}/>
        <div className="actions">{save('保存 AI 设置',
          done=>host.saveAI(s.provider,s.url,s.model,secret,s.ollama,s.ollamaModel,done),
          ()=>{setSecret(''); forget('provider','url','model','ollama','ollamaModel')})}</div>
      </Panel>
      case 'updates': return <Panel title={'EveTech  '+s.version}>
        <Notice text={s.updateLabel}/>
        <div className="line wrap">{act('check',s.updateAction,s.updating)}{act('local','从文件更新…',s.updating)}</div>
        {s.updateDownloading && <progress aria-label="软件更新下载进度"
          max={s.updateProgressMax > 0 ? s.updateProgressMax : undefined}
          value={s.updateProgressMax > 0 ? s.updateProgress : undefined}/>}
        <Notice text={s.updateStatus} live={!s.updateDownloading}/>
        <Toggle label="启动时自动检查更新（每天一次）" color={accent} value={s.auto}
          change={v=>host.saveUpdates(v,ok=>toast(ok?'更新偏好已保存':'保存失败'))}/>
      </Panel>
    }
  }
  return <><Workbench shell={s.workspace} host={host} color={accent} webgl={webgl} version={s.version}><main>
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
      <div style={{'--index':keys.indexOf(s.section),'--count':keys.length} as CSSProperties}>
        <GlassTabs aria-label="设置分区" className="tabs section-tabs" size="lg" value={s.section} options={sections} onValueChange={go}/>
      </div>
    </header>
    <Slide id={s.section} sequence={keys} inner go={go} marker=".section-tabs"
      preview={key=><div className="page-body">{render(key)}</div>}>
      <div className="page-body">{render(s.section)}</div>
    </Slide>
  </main></Workbench><GlassToaster toaster={toast} title="设置通知"/></>
}

type Pywv2 = {
  on: (event: string, handler: (detail: unknown) => void) => void
}

type Host = {
  renderSettings?: (state: State) => void
  pywv2?: Pywv2
  chrome?: { webview?: { postMessage: (text: string) => void } }
}

const COMMANDS = [
  'ready', 'openSection', 'setMonitoring', 'openExamples', 'checkUpdates',
  'applyAppearance', 'saveMonitoring', 'saveMonitor', 'saveKeyboard', 'saveMemory', 'saveUpdates', 'saveBing',
  'saveAI', 'saveGoose', 'refreshModels', 'navigate', 'capture', 'interact',
  'action', 'painted', 'prepareSweep',
] as const

const hostWindow = window as unknown as Host

// The glass layer talks to Python over WebView2's message channel: commands are
// posted with an id and answered with a dispatched "result" event.
function connect(bridge: Pywv2): Bridge {
  const pending = new Map<number, ((value: unknown) => void)[]>()
  let next = 1
  bridge.on('result', detail => {
    const answer = detail as { id?: number; ok?: unknown }
    const callbacks = pending.get(Number(answer?.id))
    if (!callbacks) return
    pending.delete(Number(answer.id))
    callbacks.forEach(done => done(answer.ok))
  })
  const post = hostWindow.chrome?.webview?.postMessage
  const host: Record<string, (...args: unknown[]) => void> = {}
  for (const name of COMMANDS) {
    host[name] = (...args: unknown[]) => {
      const callbacks = args.filter(arg => typeof arg === 'function') as ((value: unknown) => void)[]
      const plain = args.filter(arg => typeof arg !== 'function')
      const id = next++
      if (callbacks.length) pending.set(id, callbacks)
      try {
        post?.(JSON.stringify({ id, name, args: plain }))
      } catch {
        callbacks.forEach(done => done(false))
      }
    }
  }
  return host as unknown as Bridge
}

let booted = false

function boot() {
  const bridge = hostWindow.pywv2
  if (!bridge || booted) return
  booted = true
  // The component installs window.renderSettings from its effect and then calls
  // host.ready(), which is what makes Python publish the first state.
  bridge.on('state', state => hostWindow.renderSettings?.(state as State))
  createRoot(document.getElementById('root')!).render(<Workspace host={connect(bridge)}/>)
}

// The WebView2 shim may arrive after the bundled module script, so poll briefly
// as well as listening for its announcement.
boot()
window.addEventListener('pywv2ready', boot)
const bootTimer = window.setInterval(() => {
  if (booted) window.clearInterval(bootTimer)
  else boot()
}, 150)
