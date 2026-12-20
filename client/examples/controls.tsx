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
type AiLevel = {level:string, value:string}
type AiModel = {id:string, name:string, context_window:string, max_output_tokens:string,
  input_types:string[], reasoning:boolean, levels:AiLevel[]}
type AiProvider = {id:string, name:string, origin:string, protocol:string, url:string, retry:string,
  models:AiModel[], custom?:boolean, has_defaults?:boolean, has_key?:boolean, key_hint?:string,
  key_source?:string, key_saved?:boolean, needs_key?:boolean, ready?:boolean, protocol_label?:string, retry_label?:string}
type AiData = {ok:boolean, message?:string, models?:Partial<AiModel>[]}
type State = {
  presets:(Option & {url:string,model:string})[], workspace:Shell,
  section:string, version:string, location:string, theme:string, material:string, dark:boolean, palette:Palette,
  themes:(Option & {colors:Palette})[], monitor:boolean, etw:boolean, memory:boolean, threshold:number,
  popupSeconds:number, popupMin:number, popupMax:number,
  startup:boolean, eventLog:string, path:string, detected:string, provider:string, url:string, model:string,
  ollama:string, ollamaModel:string, models:Option[], aiStatus:string, localStatus:string, readingModels:boolean,
  aiProviders:AiProvider[], aiCurrent:{provider:string, model:string}, aiCatalog:AiProvider[],
  aiProtocols:Option[], aiRetries:Option[], aiInputTypes:Option[], aiThinkingLevels:string[],
  aiAccount:{name:string, signedIn:boolean}, aiError:string,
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
  saveAIProvider:(id:string, data:AiProvider, secret:string, clearKey:boolean, done:(result:AiData)=>void)=>void
  deleteAIProvider:(id:string, done:(result:AiData)=>void)=>void
  selectAIModel:(provider:string, model:string, done:(result:AiData)=>void)=>void
  discoverAIModels:(id:string, data:AiProvider, secret:string, done:(result:AiData)=>void)=>void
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

const clone = <T,>(value:T):T => JSON.parse(JSON.stringify(value))
const DEFAULT_AI_LEVELS: AiLevel[] = [
  {level:'off', value:'关闭思考'}, {level:'low', value:'low'},
  {level:'medium', value:'medium'}, {level:'high', value:'high'},
]
const blankProvider = (): AiProvider => ({
  id:'', name:'自定义 API', origin:'custom', protocol:'openai-chat', url:'', retry:'transient',
  models:[], custom:true, has_defaults:false,
})

function AIServiceSettings({s,host,accent,toast}:{s:State,host:Bridge,accent:string,toast:(message:string)=>void}) {
  type Edit = {id:string, isNew:boolean, data:AiProvider}
  const [editing,setEditing] = useState<Edit|null>(null)
  const [secret,setSecret] = useState('')
  const [clearKey,setClearKey] = useState(false)
  const [customOpen,setCustomOpen] = useState(false)
  const [expanded,setExpanded] = useState<Record<number,boolean>>({})
  const [dragged,setDragged] = useState<number|null>(null)
  const [fetching,setFetching] = useState(false)
  const [saving,setSaving] = useState(false)
  const [message,setMessage] = useState('')
  const original = editing && !editing.isNew ? s.aiProviders.find(p=>p.id===editing.id) : undefined
  const hasKey = !!(original?.has_key || editing?.data.has_key)
  const keySource = original?.key_source || editing?.data.key_source || ''
  const keySaved = !!(original?.key_saved || original?.key_source === 'saved')
  const shortcutInput = /^\d{6}$/.test(secret.trim())
  const endpointChanged = !!(original && (original.protocol !== editing!.data.protocol || original.url !== editing!.data.url))
  const templateOptions = [{value:'custom', label:'自定义 API'},
    ...s.aiCatalog.map(t=>({value:t.origin, label:t.name}))]

  const currentModels = s.aiProviders.flatMap(p => p.models.map(m=>({
    value:p.id+'|'+m.id, label:p.name+' · '+(m.name || m.id),
  })))
  const currentValue = s.aiCurrent.model ? s.aiCurrent.provider+'|'+s.aiCurrent.model : ''
  const currentTemplate = editing?.isNew ? (editing.data.origin || 'custom') : ''

  function beginEdit(provider:AiProvider) {
    setEditing({id:provider.id, isNew:false, data:clone(provider)})
    setSecret(''); setClearKey(false); setCustomOpen(false); setExpanded({}); setMessage('')
  }
  function beginAdd() {
    setEditing({id:'', isNew:true, data:blankProvider()})
    setSecret(''); setClearKey(false); setCustomOpen(true); setExpanded({}); setMessage('')
  }
  function changeTemplate(origin:string) {
    const template = s.aiCatalog.find(t=>t.origin===origin)
    setEditing(old => old ? {...old, data: template ? {...clone(template), id:''} : blankProvider()} : old)
    setSecret(''); setClearKey(false)
    setExpanded({}); setMessage('')
  }
  function changeDraft(patch:Partial<AiProvider>) {
    setEditing(old => old ? {...old, data:{...old.data, ...patch}} : old)
  }
  function changeModel(index:number, patch:Partial<AiModel>) {
    setEditing(old => {
      if(!old) return old
      const models = old.data.models.map((model,i)=>i===index ? {...model, ...patch} : model)
      return {...old, data:{...old.data, models}}
    })
  }
  function addModel() {
    if(!editing) return
    const index = editing.data.models.length
    const models = [...editing.data.models, {id:'', name:'', context_window:'', max_output_tokens:'',
      input_types:['text','image'], reasoning:false, levels:[]}]
    setEditing(old => old ? {...old, data:{...old.data, models}} : old)
    setExpanded(old => ({...old, [index]:true}))
  }
  function removeModel(index:number) {
    setEditing(old => old ? {...old, data:{...old.data, models:old.data.models.filter((_,i)=>i!==index)}} : old)
    setExpanded({})
  }
  function moveModel(index:number, delta:number) {
    setEditing(old => {
      if(!old) return old
      const target = index + delta
      if(target < 0 || target >= old.data.models.length) return old
      const models = [...old.data.models]
      ;[models[index], models[target]] = [models[target], models[index]]
      return {...old, data:{...old.data, models}}
    })
    setExpanded({})
  }
  function dropModel(target:number) {
    if(dragged === null || dragged === target) { setDragged(null); return }
    setEditing(old => {
      if(!old) return old
      const models = [...old.data.models]
      const [moved] = models.splice(dragged, 1)
      models.splice(target, 0, moved)
      return {...old, data:{...old.data, models}}
    })
    setDragged(null)
    setExpanded({})
  }
  function toggleInput(index:number, kind:string) {
    setEditing(old => {
      if(!old) return old
      const models = old.data.models.map((model,i)=>{
        if(i!==index) return model
        const next = model.input_types.includes(kind)
          ? model.input_types.filter(value=>value!==kind)
          : [...model.input_types, kind]
        return {...model, input_types: next.length ? next : [kind]}
      })
      return {...old, data:{...old.data, models}}
    })
  }
  function changeReasoning(index:number, enabled:boolean) {
    setEditing(old => {
      if(!old) return old
      const models = old.data.models.map((model,i)=>{
        if(i!==index) return model
        if(!enabled) return {...model, reasoning:false}
        return {...model, reasoning:true, levels: model.levels.length ? model.levels : clone(DEFAULT_AI_LEVELS)}
      })
      return {...old, data:{...old.data, models}}
    })
  }
  function changeLevel(modelIndex:number, levelIndex:number, patch:Partial<AiLevel>) {
    setEditing(old => {
      if(!old) return old
      const models = old.data.models.map((model,i)=>i===modelIndex ? {
        ...model, levels: model.levels.map((level,j)=>{
          if(j!==levelIndex) return level
          const next = {...level, ...patch}
          if(patch.level && patch.level !== level.level) {
            const current = level.value.trim()
            if(patch.level === 'off') next.value = '关闭思考'
            else if(!current || current === level.level || level.level === 'off') next.value = patch.level
          }
          return next
        }),
      } : model)
      return {...old, data:{...old.data, models}}
    })
  }
  function addLevel(modelIndex:number) {
    setEditing(old => {
      if(!old) return old
      const models = old.data.models.map((model,i)=>{
        if(i!==modelIndex) return model
        const used = new Set(model.levels.map(level=>level.level))
        const level = s.aiThinkingLevels.find(item=>!used.has(item))
        if(!level) return model
        return {...model, levels:[...model.levels, {level, value: level==='off' ? '关闭思考' : level}]}
      })
      return {...old, data:{...old.data, models}}
    })
  }
  function removeLevel(modelIndex:number, levelIndex:number) {
    setEditing(old => old ? {...old, data:{...old.data, models:old.data.models.map((model,i)=>i===modelIndex ? {
      ...model, levels: model.levels.filter((_,j)=>j!==levelIndex),
    } : model)}} : old)
  }
  function restoreModels() {
    if(!editing) return
    const template = s.aiCatalog.find(t=>t.origin===editing.data.origin)
    if(!template) {
      setMessage('这个提供商没有内置的默认模型目录。')
      return
    }
    changeDraft({models:clone(template.models)})
    setExpanded({})
    setMessage('已恢复默认模型目录，保存后生效。')
  }
  function discoverModels() {
    if(!editing || fetching) return
    setFetching(true)
    setMessage('正在获取可用模型…')
    host.discoverAIModels(editing.isNew ? '' : editing.id, editing.data, secret, result=>{
      setFetching(false)
      if(!result?.ok) {
        setMessage(result?.message || '读取模型列表失败。')
        return
      }
      const found = result.models || []
      setEditing(old => {
        if(!old) return old
        const seen = new Set(old.data.models.map(model=>model.id))
        const incoming = found.flatMap(raw=>{
          const id = String(raw.id || '').trim()
          if(!id || seen.has(id)) return []
          seen.add(id)
          const input = Array.isArray(raw.input_types)
            ? raw.input_types.filter(value=>value==='text' || value==='image') : []
          return [{
            id, name: raw.name || id, context_window: raw.context_window || '',
            max_output_tokens: raw.max_output_tokens || '', input_types: input.length ? input : ['text','image'],
            reasoning:false, levels:[],
          }]
        })
        return {...old, data:{...old.data, models:[...old.data.models, ...incoming]}}
      })
      setMessage(`找到 ${found.length} 个可用模型${found.length ? '（已追加新模型，保留现有设置）' : ''}。`)
    })
  }
  function validateDraft(): string {
    if(!editing) return ''
    if(!editing.data.name.trim()) return '请输入显示名称。'
    if(!editing.data.url.trim()) return '请输入 API 地址。'
    const ids = new Set<string>()
    for(const model of editing.data.models) {
      const id = model.id.trim()
      if(!id) return '模型 ID 不能为空。'
      if(ids.has(id)) return `模型 ID「${id}」重复。`
      ids.add(id)
      if(!model.input_types.length) return `模型「${id}」至少需要选择一种输入类型。`
      for(const [label, value] of [['上下文窗口', model.context_window], ['最大输出 token 数', model.max_output_tokens]] as const) {
        if(value.trim() && !/^[0-9]+\s*[KkMm]?$/.test(value.trim())) return `${label}需要是非负整数，可带 K 或 M 单位。`
      }
      if(model.reasoning) {
        const levels = new Set<string>()
        for(const level of model.levels) {
          if(levels.has(level.level)) return `模型「${id}」存在重复的推理档位。`
          if(!level.value.trim()) return `模型「${id}」的推理档位缺少 API 参数值。`
          levels.add(level.level)
        }
        if(!model.levels.some(level=>level.level!=='off')) return `模型「${id}」至少需要一个非 off 档位。`
      }
    }
    return ''
  }
  function saveProvider() {
    if(!editing || saving || fetching) return
    const error = validateDraft()
    if(error) { setMessage(error); return }
    setSaving(true)
    setMessage('')
    host.saveAIProvider(editing.isNew ? '' : editing.id, editing.data, secret, clearKey, result=>{
      setSaving(false)
      if(!result?.ok) {
        setMessage(result?.message || '保存失败，请检查设置。')
        return
      }
      setEditing(null); setSecret(''); setClearKey(false); setMessage(''); setExpanded({})
      toast(result?.message || '提供商已保存')
    })
  }
  function removeProvider(provider:AiProvider) {
    if(!window.confirm(`确定删除「${provider.name}」吗？`)) return
    host.deleteAIProvider(provider.id, result=>{
      if(!result?.ok) toast(result?.message || '删除失败')
      else toast('提供商已删除')
    })
  }
  function modelHeader() {
    if(!editing) return ''
    const template = s.aiCatalog.find(t=>t.origin===editing.data.origin)
    const customCatalog = !template || JSON.stringify(template.models) !== JSON.stringify(editing.data.models)
    return customCatalog ? '已自定义模型目录' : '使用默认模型目录'
  }

  return <>
    <div className="ai-current-line">
      {currentModels.length ? <GlassSelect label="当前使用" options={currentModels}
        value={currentValue} onValueChange={value=>{
          if(!value || value === currentValue) return
          const [provider, model] = value.split('|')
          if(!provider || !model) return
          host.selectAIModel(provider, model, result=>{
            if(!result?.ok) toast(result?.message || '切换模型失败')
            else toast('当前模型已切换')
          })
        }}/> : <p>还没有可用模型。添加一个提供商并配置模型后在这里选择。</p>}
    </div>
    {s.aiError ? <Notice text={s.aiError}/> : null}
    {s.aiAccount?.signedIn ? <div className="ai-provider ai-account">
      <span className="ai-dot ok" aria-hidden="true"/>
      <span className="ai-name">{s.aiAccount.name}</span>
      <span className="ai-tag">已登录</span>
    </div> : null}
    {s.aiProviders.length === 0 ? <Notice text="还没有配置模型提供商。添加一个提供商，填入 API 密钥和模型目录后即可使用。"/> : null}
    {editing ? <section className="ai-editor" aria-label={editing.isNew ? '添加模型提供商' : `编辑 ${editing.data.name}`}>
      <div className="ai-editor-head">
        <span className="ai-name">{editing.isNew ? '添加模型提供商' : editing.data.name}</span>
        <span className={"ai-dot " + ((editing.isNew ? !editing.data.needs_key : (editing.data.ready ?? true)) ? 'ok' : 'missing')} aria-hidden="true"/>
      </div>
      {editing.isNew ? <GlassSelect label="模板" options={templateOptions} value={currentTemplate} onValueChange={changeTemplate}/> : null}
      <div className="field">
        <span>API 密钥 <span className="ai-help" title="保存后，API 密钥会使用 Windows 数据保护加密存储在当前用户的数据目录。DeepSeek 六位快捷码解锁的密钥仅在本次会话有效。">?</span></span>
        <GlassInput className="w-full!" aria-label="API 密钥" value={secret} type="password" autoComplete="new-password"
          clearLabel="清空" onValueChange={value=>{ setSecret(value); if(value) setClearKey(false) }} placeholder={
            clearKey ? '保存后将清除已保存的 API 密钥'
              : endpointChanged && hasKey ? '地址已修改，请重新输入 API 密钥'
              : hasKey ? `使用${keySource==='env' ? '环境变量' : keySaved ? '已保存' : '本次会话'}的 API 密钥${original?.key_hint ? `（${original.key_hint}）` : ''}，留空保持不变`
              : '输入 API 密钥（保存后加密存储；DeepSeek 六位快捷码仅本次会话）'}/>
      </div>
      {shortcutInput ? <p className="ai-key-hint warn">六位快捷码解锁的密钥只在本次会话有效，不会写入本机。</p>
        : secret ? <p className="ai-key-hint">保存时会使用新的 API 密钥。</p>
        : endpointChanged && hasKey ? <p className="ai-key-hint warn">{keySaved ? '地址或协议已修改，保存时会清除已保存的旧 API 密钥。' : '地址或协议已修改，请重新填写 API 密钥。'}</p>
        : clearKey ? <p className="ai-key-hint warn">保存后会清除已保存的 API 密钥。</p>
        : keySaved ? <p className="ai-key-hint">使用已保存的 API key。</p>
        : hasKey && keySource==='env' ? <p className="ai-key-hint">使用环境变量中的 API 密钥。</p>
        : hasKey ? <p className="ai-key-hint">使用本次会话的 API 密钥。</p>
        : <p>API 密钥会在保存后使用 Windows 数据保护存储在本机，仅当前 Windows 用户可用。</p>}
      {keySaved && !endpointChanged && !secret ? <button type="button" className="ai-link-button"
        onClick={()=>setClearKey(value=>!value)}>{clearKey ? '取消清除' : '清除已保存的 API 密钥'}</button> : null}
      <button type="button" className="ai-section-toggle" aria-expanded={customOpen}
        onClick={()=>setCustomOpen(value=>!value)}>
        <span aria-hidden="true">{customOpen ? '⌄' : '›'}</span> 自定义设置
      </button>
      {customOpen ? <>
        <div className="ai-editor-grid">
          <div className="field"><span>显示名称</span><GlassInput className="w-full!" aria-label="显示名称"
            value={editing.data.name} onValueChange={name=>changeDraft({name})} placeholder="用于在列表中区分提供商"/></div>
          <div className="field"><span>API 地址</span><GlassInput className="w-full!" aria-label="API 地址"
            value={editing.data.url} onValueChange={url=>changeDraft({url})}
            placeholder={editing.data.protocol==='ollama' ? 'http://127.0.0.1:11434'
              : editing.data.protocol==='anthropic-messages' ? 'https://服务地址' : 'https://服务地址/v1'}/></div>
        </div>
        <div className="ai-editor-grid">
          <GlassSelect label="API 协议" options={s.aiProtocols} value={editing.data.protocol}
            onValueChange={protocol=>changeDraft({protocol})}/>
          <GlassSelect label="重试策略" options={s.aiRetries} value={editing.data.retry}
            onValueChange={retry=>changeDraft({retry})}/>
        </div>
        <div className="ai-model-head">
          <div><strong>模型目录</strong><span className="ai-muted">{modelHeader()}</span></div>
          <div className="line">
            <GlassButton disabled={!editing.data.has_defaults || fetching || saving} onClick={restoreModels}>恢复默认模型</GlassButton>
            <GlassButton disabled={fetching || saving} onClick={discoverModels}>{fetching ? '正在获取…' : '获取可用模型'}</GlassButton>
          </div>
        </div>
        <div className="ai-model-list">
          {editing.data.models.map((model,index)=><div className={"ai-model" + (dragged===index ? ' dragging' : '')} key={index}
            onDragOver={event=>{ if(dragged!==null) event.preventDefault() }} onDrop={()=>dropModel(index)}>
            <div className="ai-model-row">
              <span className="ai-drag" draggable aria-label="拖动调整模型顺序" title="拖动调整模型顺序"
                onDragStart={event=>{ setDragged(index); event.dataTransfer.effectAllowed='move' }}
                onDragEnd={()=>setDragged(null)}>≡</span>
              <GlassInput className="ai-model-id" aria-label="模型 ID" value={model.id}
                onValueChange={id=>changeModel(index,{id})} placeholder="模型 ID"/>
              <GlassInput className="ai-model-name" aria-label="模型显示名称" value={model.name}
                onValueChange={name=>changeModel(index,{name})} placeholder="显示名称（可选）"/>
              <span className="ai-row-tools">
                <button type="button" className="ai-icon" title="上移" aria-label="上移模型"
                  disabled={index===0} onClick={()=>moveModel(index,-1)}>↑</button>
                <button type="button" className="ai-icon" title="下移" aria-label="下移模型"
                  disabled={index===editing.data.models.length-1} onClick={()=>moveModel(index,1)}>↓</button>
                <button type="button" className="ai-icon" title={expanded[index] ? '收起模型选项' : '展开模型选项'}
                  aria-label={expanded[index] ? '收起模型选项' : '展开模型选项'}
                  aria-expanded={!!expanded[index]}
                  onClick={()=>setExpanded(old=>({...old,[index]:!old[index]}))}>{expanded[index] ? '⌄' : '›'}</button>
                <button type="button" className="ai-icon danger" title="删除模型" aria-label="删除模型"
                  onClick={()=>removeModel(index)}>🗑</button>
              </span>
            </div>
            {expanded[index] ? <div className="ai-model-options">
              <div className="ai-editor-grid">
                <div className="field"><span>上下文窗口</span><GlassInput className="w-full!" aria-label="上下文窗口"
                  value={model.context_window} onValueChange={context_window=>changeModel(index,{context_window})}
                  placeholder="1M"/></div>
                <div className="field"><span>最大输出 token 数</span><GlassInput className="w-full!" aria-label="最大输出 token 数"
                  value={model.max_output_tokens} onValueChange={max_output_tokens=>changeModel(index,{max_output_tokens})}
                  placeholder="128K"/></div>
              </div>
              <div className="ai-input-types"><span>输入类型</span><div className="line">
                {s.aiInputTypes.map(item=><label className="plain" key={item.value}>
                  <input type="checkbox" checked={model.input_types.includes(item.value)}
                    onChange={()=>toggleInput(index,item.value)}/> {item.label}
                </label>)}
              </div></div>
              <Toggle label="推理等级" color={accent} value={model.reasoning}
                change={value=>changeReasoning(index,value)}/>
              {model.reasoning ? <div className="ai-levels">
                <div className="ai-level-head"><span>档位</span><span>API 参数值</span><span/></div>
                {model.levels.map((level,levelIndex)=><div className="ai-level-row" key={levelIndex}>
                  <select className="ai-select" aria-label="档位" value={level.level}
                    onChange={event=>changeLevel(index,levelIndex,{level:event.target.value})}>
                    {s.aiThinkingLevels.map(option=><option key={option} value={option}
                      disabled={model.levels.some((other,j)=>j!==levelIndex && other.level===option)}>{option}</option>)}
                  </select>
                  <input className="ai-textinput" aria-label="API 参数值" value={level.value}
                    disabled={level.level==='off'} onChange={event=>changeLevel(index,levelIndex,{value:event.target.value})}
                    placeholder="API 参数值"/>
                  <button type="button" className="ai-icon danger" title="删除档位" aria-label="删除档位"
                    onClick={()=>removeLevel(index,levelIndex)}>🗑</button>
                </div>)}
                <div><GlassButton onClick={()=>addLevel(index)}>＋ 添加档位</GlassButton></div>
              </div> : null}
            </div> : null}
          </div>)}
        </div>
        <div><GlassButton onClick={addModel}>＋ 添加模型</GlassButton></div>
      </> : null}
      {message ? <Notice text={message}/> : null}
      <div className="actions">
        <GlassButton disabled={fetching || saving} onClick={()=>{setEditing(null);setSecret('');setMessage('');setExpanded({})}}>取消</GlassButton>
        <GlassButton disabled={fetching || saving} onClick={saveProvider}>{saving ? '正在保存…' : '保存'}</GlassButton>
      </div>
    </section> : null}
    <div className="ai-list">
      {s.aiProviders.filter(provider=>editing && !editing.isNew && provider.id===editing.id ? false : true)
        .map(provider=><div className="ai-provider" key={provider.id}>
          <span className={"ai-dot " + (provider.ready ? 'ok' : 'missing')} title={provider.ready ? '已配置' : '需要 API 密钥'} aria-hidden="true"/>
          <span className="ai-name">{provider.name}</span>
          {provider.custom ? <span className="ai-tag">自定义</span> : null}
          <span className="ai-spacer"/>
          <div className="line ai-provider-actions">
            <GlassButton onClick={()=>beginEdit(provider)}>编辑</GlassButton>
            <GlassButton onClick={()=>removeProvider(provider)}>删除</GlassButton>
          </div>
        </div>)}
    </div>
    <div><GlassButton onClick={beginAdd}>＋ 添加模型提供商</GlassButton></div>
  </>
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
        <p>填入各提供商的 API 密钥即可使用其模型。API 密钥会使用 Windows 数据保护加密保存在本机；提供商的协议、模型目录和重试策略同样保存在本机。</p>
        <AIServiceSettings s={s} host={host} accent={accent} toast={toast}/>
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
  'saveAI', 'saveAIProvider', 'deleteAIProvider', 'selectAIModel', 'discoverAIModels',
  'saveGoose', 'refreshModels', 'navigate', 'capture', 'interact',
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
