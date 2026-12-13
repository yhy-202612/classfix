"""Per-screen placement and collision-free animations for classroom prompts."""

from collections import deque

from PySide6.QtCore import (QEasingCurve, QObject, QParallelAnimationGroup, QPoint,
                            QSequentialAnimationGroup, QVariantAnimation)
from PySide6.QtGui import QRegion

from ..monitor import screen_for_window


class PopupStack(QObject):
    def __init__(self, app):
        super().__init__(app)
        self.app = app
        self.lanes = {}
        self.placements = {}
        app.screenRemoved.connect(self._screen_removed)

    def show(self, popup, location):
        if popup in self.placements:
            return True
        screen = screen_for_window(self.app, location)
        if screen not in self.lanes:
            self.lanes[screen] = _ScreenStack(screen, self)
        lane = self.lanes[screen]
        self.placements[popup] = lane
        lane.waiting.append(popup)
        lane.advance()
        return True

    def remove(self, popup):
        lane = self.placements.pop(popup, None)
        if lane is not None:
            lane.remove(popup)

    def slide_out(self, popup):
        lane = self.placements.get(popup)
        if lane is not None and popup in lane.visible:
            lane.closing.add(popup)
            lane.advance()

    def _screen_removed(self, screen):
        lane = self.lanes.pop(screen, None)
        if lane is None:
            return
        lane._detached = True
        lane.animation.stop()
        for popup in (*lane.visible, *lane.waiting):
            if popup in lane.closing:
                popup.close()
                continue
            self.placements.pop(popup, None)
            popup._moving_screens = True
            popup.hide()
            popup._moving_screens = False
            self.show(popup, 0)
        lane.deleteLater()


class _ScreenStack(QObject):
    MARGIN = 16
    GAP = 11
    ENTER_MS = 216
    EXIT_MS = 168
    REFLOW_MS = 248
    STAGGER_MS = 64

    def __init__(self, screen, stack):
        super().__init__(stack)
        self.geometry = screen.availableGeometry()
        self.visible = []
        self.waiting = deque()
        self.closing = set()
        self._leaving = ()
        self._finishing = False
        self._detached = False
        self.animation = QParallelAnimationGroup(self)
        self.animation.finished.connect(self.advance)
        screen.availableGeometryChanged.connect(self._resize)

    def remove(self, popup):
        # Leave other cards at their current animated positions and start the
        # next layout from there. A still-waiting card has no window to hide.
        if not self._finishing:
            self._interrupt()
        self.closing.discard(popup)
        if popup in self.visible:
            self.visible.remove(popup)
            popup.hide()
            popup.clearMask()
        else:
            self.waiting.remove(popup)
        self.advance()

    def _interrupt(self):
        self.animation.stop()
        self._clear_motion()
        self._leaving = ()

    def _clear_motion(self):
        # PySide 6.8 can release children mid-iteration in clear() on a batch.
        while self.animation.animationCount():
            self.animation.takeAnimation(0).deleteLater()

    def _resize(self, geometry):
        self.geometry = geometry
        self._interrupt()
        height = sum(item.height() + self.GAP for item in self.visible)
        expired = []
        while len(self.visible) > 1 and height - self.GAP > geometry.height() - 2 * self.MARGIN:
            popup = self.visible.pop()
            height -= popup.height() + self.GAP
            self.waiting.appendleft(popup)
            popup._moving_screens = True
            popup.hide()
            popup._moving_screens = False
            if popup in self.closing:
                expired.append(popup)
        for popup in expired:
            popup.close()
        self.advance()

    def advance(self):
        if self._detached or self._finishing or self.animation.state() == self.animation.State.Running:
            return
        self._clear_motion()
        if self._leaving:
            # Closing a card can synchronously enqueue another via MediaAlerts.
            self._finishing = True
            try:
                for popup in self._leaving:
                    if popup in self.visible:
                        popup.close()
            finally:
                self._finishing = False
                self._leaving = ()
        geometry = self.geometry
        self._leaving = tuple(popup for popup in self.visible if popup in self.closing)
        if self._leaving:
            for popup in self._leaving:
                end = QPoint(geometry.right(), popup.y())
                self._add_motion(popup, end, geometry, self.EXIT_MS, QEasingCurve.Type.InCubic)
            self.animation.start()
            return

        # Oldest first, bottom to top. An arriving notification must never
        # displace a volume slider or a button the user is about to press.
        bottom = geometry.bottom() + 1 - self.MARGIN
        for popup in self.visible:
            bottom -= popup.height()
            end = self._position(popup, geometry, bottom)
            if popup.pos() != end:
                self._add_motion(popup, end, geometry, self.REFLOW_MS, QEasingCurve.Type.InOutCubic)
            bottom -= self.GAP
        if self.animation.animationCount():
            self.animation.start()
            return

        # Admit a burst in order, after any holes have closed. A single tall
        # card may use the margins on a small display.
        index = 0
        while self.waiting:
            popup = self.waiting[0]
            bottom -= popup.height()
            if self.visible and bottom < geometry.top() + self.MARGIN:
                break
            self.waiting.popleft()
            end = self._position(popup, geometry, bottom)
            bottom -= self.GAP
            popup.move(geometry.right(), end.y())
            popup.setMask(QRegion(0, 0, 1, popup.height()))
            self.visible.append(popup)
            popup.show_without_activation()
            self._add_motion(popup, end, geometry, self.ENTER_MS, QEasingCurve.Type.OutQuart,
                             delay=min(index, 3) * self.STAGGER_MS)
            index += 1
        if index:
            self.animation.start()

    def _position(self, popup, geometry, y):
        return QPoint(max(geometry.left(), geometry.right() + 1 - self.MARGIN - popup.width()),
                      max(geometry.top(), y))

    def _add_motion(self, popup, end, geometry, duration, curve, delay=0):
        animation = QVariantAnimation()
        animation.setDuration(duration)
        animation.setEasingCurve(curve)
        animation.setStartValue(popup.pos())
        animation.setEndValue(end)

        def frame(position):
            # A native top-level window can cross onto the neighbouring display
            # between move() and setMask(). Shrink before leaving, grow after
            # moving in. Interior frames need no new mask.
            outward = position.x() > popup.x()
            if not outward:
                popup.move(position)
            clip = geometry.translated(-position).intersected(popup.rect())
            if clip == popup.rect():
                if not popup.mask().isEmpty():
                    popup.clearMask()
            elif not clip.isEmpty():
                popup.setMask(QRegion(clip))
            if outward:
                popup.move(position)

        animation.valueChanged.connect(frame)
        if delay:
            sequence = QSequentialAnimationGroup()
            sequence.addPause(delay)
            sequence.addAnimation(animation)
            animation = sequence
        self.animation.addAnimation(animation)
