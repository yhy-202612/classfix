import { useEffect, useState } from 'react'
import { createRoot } from 'react-dom/client'
import { GlassActionButton, GlassTabs } from '@/components/liquid-glass'
import { Checkbox } from '@/components/liquid-glass/controls/Checkbox'
import { RangeSlider } from '@/components/liquid-glass/controls/RangeSlider'
import { Switch } from '@/components/liquid-glass/controls/Switch'
import { GlassSelect } from '@/components/liquid-glass/glass-select'
import { GlassSearch } from '@/components/liquid-glass/glass-search'
import { GlassDropdownMenu, GlassDropdownMenuContent, GlassDropdownMenuItem, GlassDropdownMenuTrigger } from '@/components/liquid-glass/glass-dropdown-menu'
import { createToaster, GlassToaster } from '@/components/liquid-glass/glass-toast'
import './src/styles.css'
import './controls.css'

const sections = [
  { value: 'appearance', label: '外观' },
  { value: 'monitor', label: '后台监视' },
  { value: 'goose', label: '桌鹅' },
  { value: 'ai', label: 'AI 服务' },
  { value: 'wallpaper', label: '壁纸' },
  { value: 'updates', label: '更新' },
]
const materials = [{ value: 'glass', label: '液态玻璃' }, { value: 'classic', label: '经典' }]
const searchLayers = [{ value: 'settings', label: '设置', items: sections }]
const initial = {
  section: 'appearance', monitor: true, etw: true, memory: true, threshold: 25,
  theme: 'light', material: 'glass', themes: [{value: 'light', label: '银灰'}],
  background: '#f8f8fa', dark: false,
}
type State = typeof initial
type Bridge = {
  state: { connect: (callback: (state: State) => void) => void }
  ready: () => void
  openSection: (section: string) => void
  setMonitoring: (enabled: boolean) => void
  openExamples: () => void
  checkUpdates: () => void
  applyAppearance: (theme: string, material: string, x: number, y: number, callback: (ok: boolean) => void) => void
  saveMonitoring: (threshold: number, etw: boolean, memory: boolean, callback: (ok: boolean) => void) => void
}
type QtWindow = Window & {
  qt?: { webChannelTransport: unknown }
  QWebChannel?: new (transport: unknown, ready: (channel: { objects: { settings: Bridge } }) => void) => unknown
}

function SettingsControls() {
  const [bridge, setBridge] = useState<Bridge>()
  const [state, setState] = useState(initial)
  const [appearance, setAppearance] = useState<Partial<Pick<State, 'theme' | 'material'>>>({})
  const [monitoring, setMonitoring] = useState<Partial<Pick<State, 'threshold' | 'etw' | 'memory'>>>({})
  const [toast] = useState(() => createToaster())
  const [webgl] = useState(() => Boolean(document.createElement('canvas').getContext('webgl2')))
  const { theme, material, threshold, etw, memory } = { ...state, ...appearance, ...monitoring }
  useEffect(() => {
    const host = window as QtWindow
    if (!host.QWebChannel || !host.qt?.webChannelTransport) return
    new host.QWebChannel(host.qt.webChannelTransport, ({objects}) => {
      const settings = objects.settings
      settings.state.connect((current) => {
        setState(current)
        document.documentElement.style.setProperty('--background', current.background)
        document.documentElement.dataset.theme = current.dark ? 'dark' : 'light'
      })
      setBridge(settings)
      settings.ready()
    })
  }, [])

  function openSection(section: string) {
    setState((previous) => ({ ...previous, section }))
    bridge?.openSection(section)
  }

  async function saveAppearance() {
    if (!bridge) return
    const button = document.querySelector('[data-apply-appearance]')
    const rect = button?.getBoundingClientRect()
    const ok = await new Promise<boolean>((done) => bridge.applyAppearance(
      theme, material, Math.round(rect ? rect.left + rect.width / 2 : innerWidth / 2),
      Math.round(rect ? rect.top + rect.height / 2 : innerHeight / 2), done,
    ))
    if (!ok) throw new Error('无法保存外观')
    setAppearance({})
    toast('外观已保存')
  }

  async function saveMonitoring() {
    if (!bridge) return
    const ok = await new Promise<boolean>((done) => bridge.saveMonitoring(threshold, etw, memory, done))
    if (!ok) throw new Error('无法保存监视设置')
    setMonitoring({})
    toast('监视设置已保存')
  }

  return (
    <main className="settings-controls">
      <GlassTabs aria-label="设置分区" value={state.section} options={sections} onValueChange={openSection} />
      <div className="settings-controls-row">
        <GlassSearch label="搜索设置" placeholder="搜索设置" layers={searchLayers} limit={3}
                     className="min-w-32 flex-1" onAction={(item) => openSection(item.value)} />
        <GlassDropdownMenu>
          <GlassDropdownMenuTrigger>更多操作</GlassDropdownMenuTrigger>
          <GlassDropdownMenuContent>
            <GlassDropdownMenuItem onSelect={() => bridge?.openExamples()}>交互效果示例</GlassDropdownMenuItem>
            <GlassDropdownMenuItem onSelect={() => bridge?.checkUpdates()}>检查更新</GlassDropdownMenuItem>
          </GlassDropdownMenuContent>
        </GlassDropdownMenu>
      </div>
      <div className="settings-controls-row">
        <GlassSelect label="主题" className="min-w-0 flex-1" options={state.themes} value={theme}
                     onValueChange={(value) => value && setAppearance((old) => ({ ...old, theme: value }))} />
        <GlassSelect label="控件样式" className="min-w-0 flex-1" options={materials} value={material}
                     onValueChange={(value) => value && setAppearance((old) => ({ ...old, material: value }))} />
        <GlassActionButton data-apply-appearance onAction={saveAppearance} pendingLabel="正在应用"
                           successLabel="已应用" errorLabel="保存失败，重试"
                           resetKey={theme + '/' + material}>应用外观</GlassActionButton>
      </div>
      <div className="settings-controls-row settings-monitor-options">
        {webgl ? <Switch label="监视 PowerPoint" checked={state.monitor}
                          onChange={(value) => bridge?.setMonitoring(value)} /> :
          <label><input type="checkbox" role="switch" checked={state.monitor}
                        onChange={(event) => bridge?.setMonitoring(event.currentTarget.checked)} /> 监视 PowerPoint</label>}
        {webgl ? <Checkbox label="短时追踪" checked={etw}
                            onChange={(value) => setMonitoring((old) => ({ ...old, etw: value }))} /> :
          <label><input type="checkbox" checked={etw}
                        onChange={(event) => setMonitoring((old) => ({ ...old, etw: event.target.checked }))} /> 短时追踪</label>}
        {webgl ? <Checkbox label="内存提醒" checked={memory}
                            onChange={(value) => setMonitoring((old) => ({ ...old, memory: value }))} /> :
          <label><input type="checkbox" checked={memory}
                        onChange={(event) => setMonitoring((old) => ({ ...old, memory: event.target.checked }))} /> 内存提醒</label>}
      </div>
      <div className="settings-controls-row">
        <div className="settings-controls-slider">
          {webgl ? <RangeSlider label="低音量提醒阈值" min={5} max={80} value={threshold}
                                onChange={(value) => setMonitoring((old) => ({ ...old, threshold: value }))} /> :
            <label>低音量提醒阈值 {threshold}% <input type="range" min={5} max={80} value={threshold}
                  onChange={(event) => setMonitoring((old) => ({ ...old, threshold: event.target.valueAsNumber }))} /></label>}
        </div>
        <GlassActionButton onAction={saveMonitoring} pendingLabel="正在保存" successLabel="已保存"
                           errorLabel="保存失败，重试"
                           resetKey={[threshold, etw, memory].join('/')}>保存监视设置</GlassActionButton>
      </div>
      <GlassToaster toaster={toast} title="设置通知" />
    </main>
  )
}

createRoot(document.getElementById('root')!).render(<SettingsControls />)
