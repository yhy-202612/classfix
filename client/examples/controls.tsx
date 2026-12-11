import { useEffect, useState, useSyncExternalStore } from 'react'
import { createRoot } from 'react-dom/client'
import { GlassButton, GlassTabs } from '@/components/liquid-glass'
import { Switch } from '@/components/liquid-glass/controls/Switch'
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
const narrow = matchMedia('(max-width: 535px)')
const watchWidth = (changed: () => void) => {
  narrow.addEventListener('change', changed)
  return () => narrow.removeEventListener('change', changed)
}

type Bridge = {
  state: { connect: (fn: (section: string, monitoring: boolean, background: string, dark: boolean) => void) => void }
  ready: () => void
  openSection: (section: string) => void
  setMonitoring: (enabled: boolean) => void
  openExamples: () => void
  saveAppearance: () => void
}

type QtWindow = Window & {
  qt?: { webChannelTransport: unknown }
  QWebChannel?: new (transport: unknown, ready: (channel: { objects: { settings: Bridge } }) => void) => unknown
}

function SettingsControls() {
  const [bridge, setBridge] = useState<Bridge>()
  const [section, setSection] = useState(sections[0].value)
  const [monitoring, setMonitoring] = useState(true)
  const [webgl] = useState(() => Boolean(document.createElement('canvas').getContext('webgl2')))
  const compact = useSyncExternalStore(watchWidth, () => narrow.matches, () => false)
  const size = compact ? 'sm' : 'lg'
  useEffect(() => {
    const host = window as QtWindow
    if (!host.QWebChannel || !host.qt?.webChannelTransport) return
    new host.QWebChannel(host.qt.webChannelTransport, (channel) => {
      const settings = channel.objects.settings
      settings.state.connect((current, active, background, dark) => {
        setSection(current)
        setMonitoring(active)
        document.documentElement.style.setProperty('--background', background)
        document.documentElement.dataset.theme = dark ? 'dark' : 'light'
      })
      setBridge(settings)
      settings.ready()
    })
  }, [])
  function toggleMonitoring(value: boolean) {
    setMonitoring(value)
    bridge?.setMonitoring(value)
  }
  return (
    <main className="settings-controls">
      <GlassTabs aria-label="设置分区" size={size} value={section} options={sections}
                onValueChange={(key) => { setSection(key); bridge?.openSection(key) }} />
      <div className="settings-controls-actions">
        {webgl ? <Switch label="监视 PowerPoint" color="#66666e" checked={monitoring} onChange={toggleMonitoring} /> :
          <label className="settings-controls-switch">
            <input type="checkbox" role="switch" checked={monitoring} aria-checked={monitoring}
                   onChange={(event) => toggleMonitoring(event.currentTarget.checked)} />
            监视 PowerPoint
          </label>}
        <div>
          <GlassButton material="clear" size={size} onClick={() => bridge?.openExamples()}>效果示例</GlassButton>
          <GlassButton material="tinted" className="bg-neutral-900 text-white dark:bg-white dark:text-neutral-900"
                       size={size} onClick={() => bridge?.saveAppearance()}>应用外观</GlassButton>
        </div>
      </div>
    </main>
  )
}

createRoot(document.getElementById('root')!).render(<SettingsControls />)
