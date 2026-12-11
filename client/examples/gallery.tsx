import { useMemo, useState } from 'react'
import { createRoot } from 'react-dom/client'
import { DEMOS } from './src/docs/demos'
import './src/styles.css'
import './gallery.css'

const names = Object.keys(DEMOS).sort()

function Gallery() {
  const [search, setSearch] = useState('')
  const [active, setActive] = useState(names[0])
  const [showCode, setShowCode] = useState(false)
  const [dark, setDark] = useState(false)
  const visible = useMemo(() => names.filter((name) => name.includes(search.trim().toLowerCase())), [search])
  const { Component, source } = DEMOS[active]
  return (
    <div className="gallery">
      <header>
        <div>
          <h1>EveTech</h1>
          <p>交互效果示例</p>
        </div>
        <button aria-pressed={dark} onClick={() => {
          document.documentElement.dataset.theme = dark ? 'light' : 'dark'
          setDark(!dark)
        }}>{dark ? '浅色' : '深色'}</button>
      </header>
      <div className="gallery-body">
        <nav aria-label="示例">
          <input aria-label="搜索示例" placeholder="搜索示例…" value={search}
                 onChange={(event) => setSearch(event.target.value)} />
          <div className="gallery-list">
            {visible.map((name) => (
              <button key={name} aria-current={name === active ? 'true' : undefined}
                      onClick={() => setActive(name)}>{name.replaceAll('-', ' ')}</button>
            ))}
            {visible.length === 0 && <p>没有匹配的示例。</p>}
          </div>
        </nav>
        <main>
          <p className="gallery-count">{names.length} 个组件示例</p>
          <h2>{active.replaceAll('-', ' ')}</h2>
          <div className="gallery-example">
            <div className="gallery-heading">
              <div className="gallery-mode" role="group" aria-label="示例视图">
                <button aria-pressed={!showCode} onClick={() => setShowCode(false)}>预览</button>
                <button aria-pressed={showCode} onClick={() => setShowCode(true)}>源码</button>
              </div>
              <span>{active}.tsx</span>
            </div>
            {!showCode && <div className="gallery-stage"><Component key={active} /></div>}
            {showCode && <pre><code>{source}</code></pre>}
          </div>
        </main>
      </div>
    </div>
  )
}

createRoot(document.getElementById('root')!).render(<Gallery />)
