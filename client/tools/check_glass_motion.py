"""Run against the bundled HTML on a desktop with QtWebEngine and motion enabled.

From client/ run python tools/check_glass_motion.py. Repeat with Chromium's
--disable-webgl flag to exercise the CSS marker and first-paint shadow.
"""
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from time import monotonic

from PySide6.QtCore import QEventLoop, Qt, QTimer
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from evetech.app import create_window
from evetech.storage import Store


# Sample the actual animated geometry, including the first frame after cleanup.
WATCH = """
(selector => {
  const tabs = document.querySelector('.' + selector)
  const inner = selector === 'section-tabs'
  const track = document.querySelector((inner ? '.deck' : '.routes') + '>.slide-track')
  const soft = !!tabs.closest('.no-gl')
  const result = window.motion = {steps: [], errors: [], frames: 0}
  function sample() {
    if (window.motion !== result) return
    const box = track.parentElement.getBoundingClientRect()
    const panels = [...track.children].filter(p => !p.hasAttribute('data-staging'))
    const rects = panels.map(p => p.getBoundingClientRect())
    if (!panels.length || rects[0].left > box.left + 1 || rects.at(-1).right < box.right - 1 ||
        rects.some((r,i) => i && Math.abs(r.left - rects[i-1].right) > 1))
      result.errors.push('gap')
    if (track.dataset.phase === 'slide') {
      const moving = soft ? tabs.getAnimations({subtree:true}).some(a =>
        a.transitionProperty === 'transform' && a.playState === 'running')
        : tabs.hasAttribute('data-glass-traveling')
      if (moving) result.errors.push('early start')
      result.frames++
      for (const [i,p] of panels.entries()) {
        if (rects[i].right <= box.left || rects[i].left >= box.right) continue
        const key = inner ? p.dataset.section : p.dataset.route
        if (!result.steps.includes(key)) result.steps.push(key)
        for (const h of p.querySelectorAll('[data-glass-host]:not(.tabs):not([data-glass-ready])')) {
          const r = h.getBoundingClientRect()
          if (r.top < box.bottom && r.bottom > box.top && h.querySelector(':scope >canvas')
              && getComputedStyle(h).boxShadow === 'none') result.errors.push('missing shadow')
        }
      }
    }
    requestAnimationFrame(sample)
  }
  requestAnimationFrame(sample)
})
"""


def evaluate(page, expression):
    result = []
    loop = QEventLoop()
    QTimer.singleShot(15000, loop, loop.quit)
    page.runJavaScript(expression, lambda value: (result.append(value), loop.quit()))
    loop.exec()
    if not result:
        raise TimeoutError(expression[:120])
    return result[0]


def until(condition):
    deadline = monotonic() + 20
    while not condition():
        if monotonic() > deadline:
            raise TimeoutError("Workbench did not settle")
        QTest.qWait(55)


def check(page, group, keys):
    attribute = "section" if group == "section-tabs" else "route"
    tabs = f"document.querySelectorAll('.{group} [role=radio]')"

    def select(index):
        evaluate(page, f"{tabs}[{index}].click()")

    def settled(key):
        selector = f"[data-{attribute}]"
        return evaluate(page, f"""document.querySelectorAll('{selector}').length === 1 &&
          !!document.querySelector('[data-{attribute}="{key}"]:not([inert])')""")

    for index in (len(keys) - 1, 0):
        evaluate(page, WATCH + f"('{group}')")
        select(index)
        until(lambda: settled(keys[index]))
        QTest.qWait(80)
        samples = json.loads(evaluate(page, "JSON.stringify(window.motion)"))
        evaluate(page, "window.motion = null")
        print(group, samples)
        if samples["errors"] or set(samples["steps"]) != set(keys):
            raise AssertionError(samples)

    for index in (3, 1, 0, 2, 3, 0):
        select(index)
        QTest.qWait(65)
    until(lambda: settled(keys[0]))
    QTest.qWait(500)
    if not settled(keys[0]) or evaluate(page, "!!document.querySelector('[data-staging],[data-phase]')"):
        raise AssertionError("stale animation after rapid input")


def main():
    QApplication.setAttribute(Qt.ApplicationAttribute.AA_ShareOpenGLContexts)
    app = QApplication([])
    with TemporaryDirectory() as directory:
        root = Path(directory)
        Store(root).update_settings({"startup_prompted": "1", "monitor_enabled": "0", "ui_material": "glass"})
        window = create_window(root, offline=True)
        try:
            window.show()
            settings = window.pages["settings"][0]
            until(lambda: settings.controls_ready)
            page = settings.controls_view.page()
            until(lambda: evaluate(page, "!!document.querySelector('.section-tabs')"))
            if evaluate(page, "matchMedia('(prefers-reduced-motion:reduce)').matches"):
                raise RuntimeError("Enable animations to run the motion check")
            QTest.qWait(500)
            check(page, "main-tabs", ["settings", "modules", "home", "history"])
            check(page, "section-tabs", ["appearance", "monitor", "ai", "updates"])
        finally:
            window.close()
            app.processEvents()


if __name__ == "__main__":
    main()
