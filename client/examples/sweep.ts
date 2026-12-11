import { sweepPage } from '@/components/liquid-glass/glass-sweep'

type TransitionBridge = {
  scene: { connect: (fn: (before: string, after: string, x: number, y: number) => void) => void }
  play: { connect: (fn: () => void) => void }
  ready: () => void
  loaded: () => void
  done: () => void
}
type QtWindow = Window & {
  qt?: { webChannelTransport: unknown }
  QWebChannel?: new (transport: unknown, ready: (channel: { objects: { sweep: TransitionBridge } }) => void) => unknown
}

const host = window as QtWindow
const frame = document.querySelector('img')!
const colors = ['#009646', '#35ba00', '#8ceb5a', '#c4ff78']
// Same radial sweep and palette as the upstream glass-sweep-basic example.
if (host.QWebChannel && host.qt?.webChannelTransport) {
  new host.QWebChannel(host.qt.webChannelTransport, ({objects: {sweep}}) => {
    let next = new Image()
    let origin = { x: 0, y: 0 }
    sweep.scene.connect(async (before, after, x, y) => {
      frame.src = before
      next = new Image()
      next.src = after
      origin = { x, y }
      try {
        await Promise.all([frame.decode(), next.decode()])
        sweep.loaded()
      } catch {
        sweep.done()
      }
    })
    sweep.play.connect(() => requestAnimationFrame(() => requestAnimationFrame(() => {
      let started = false
      const observer = new MutationObserver(() => {
        if (document.querySelector('canvas[data-sweep-band]')) started = true
        else if (started) {
          observer.disconnect()
          sweep.done()
        }
      })
      observer.observe(document.body, {childList: true, subtree: true})
      if (!sweepPage({
        at: origin, from: 'center', colors, work: Promise.resolve(),
        change: () => { frame.src = next.src },
      })) {
        observer.disconnect()
        sweep.done()
      }
    })))
    sweep.ready()
  })
}
