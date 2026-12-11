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
          <h1>交互效果示例</h1>
          <p>调试 {names.length} 个原站互动示例，查看对应的 React 源码。</p>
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
          <div className="gallery-heading">
            <h2>{active.replaceAll('-', ' ')}</h2>
            <button aria-expanded={showCode} onClick={() => setShowCode(!showCode)}>
              {showCode ? '收起源码' : '查看源码'}
            </button>
          </div>
          <div className="gallery-stage"><Component key={active} /></div>
          {showCode && <pre><code>{source}</code></pre>}
        </main>
      </div>
    </div>
  )
}

createRoot(document.getElementById('root')!).render(<Gallery />)
