import { sweepPage, warmSweep } from '@/components/liquid-glass/glass-sweep'
import { defaultStyle } from '@/components/liquid-glass/glass-wave-model'

type TransitionBridge = {ready:()=>void, loaded:()=>void, done:()=>void}
type QtWindow = Window & {
  qt?: { webChannelTransport: unknown }
  QWebChannel?: new (transport: unknown, ready: (channel: { objects: { sweep: TransitionBridge } }) => void) => unknown
  prepareScene?:(before:string,x:number,y:number)=>void
  revealScene?:(after:string)=>void
  playScene?:()=>void
}

const host = window as QtWindow
const frame = document.querySelector('img')!
const colors = ['#009646', '#35ba00', '#8ceb5a', '#c4ff78']
// Compress the time axis together. Keep every spatial, optical and particle setting.
const base = defaultStyle('center')
const wave = Object.fromEntries((['travel','linger','rimFade','hairlineLinger','hairlineFade','particleLife'] as const)
  .map(key=>[key,base[key]*0.48]))
if (host.QWebChannel && host.qt?.webChannelTransport) {
  new host.QWebChannel(host.qt.webChannelTransport, ({objects: {sweep}}) => {
    const next = new Image()
    let origin = { x: 0, y: 0 }
    const cancelWarmup = warmSweep(frame,'center')
    let decoded!:()=>void
    const work = new Promise<void>(resolve=>{ decoded=resolve })
    host.revealScene = async after=>{
      next.src=after
      try { await next.decode(); decoded() } catch { sweep.done() }
    }
    host.prepareScene = async (before, x, y) => {
      cancelWarmup()
      frame.src = before
      origin = { x, y }
      try {
        await frame.decode()
        requestAnimationFrame(()=>requestAnimationFrame(()=>sweep.loaded()))
      } catch {
        sweep.done()
      }
    }
    host.playScene = () => {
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
        at: origin, from: 'center', colors, work,
        tune: { gather: 220, snap: 240, wave },
        change: () => { frame.src = next.src },
      })) {
        observer.disconnect()
        sweep.done()
      }
    }
    sweep.ready()
  })
}
