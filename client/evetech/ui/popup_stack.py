"""Per-screen placement and collision-free animations for classroom prompts."""

from collections import deque

from PySide6.QtCore import (QEasingCurve, QObject, QParallelAnimationGroup, QPoint,
                            QVariantAnimation)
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
        for popup in self.visible:
            self._place(popup, popup.pos(), geometry)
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

        # One new card per beat. Place its starting edge just below the
        # previous bottom card, then move the entire column together. Using
        # the same curve keeps adjacent cards separated even at mixed heights.
        incoming = self.waiting.popleft() if self.waiting else None
        bottom = geometry.bottom() + 1 - self.MARGIN
        if incoming is not None:
            y = bottom - incoming.height()
            if self.visible:
                y = max(y, self.visible[-1].geometry().bottom() + 1 + self.GAP)
            incoming.setMask(QRegion(-1, -1, 1, 1))
            self._place(incoming, QPoint(geometry.right(), y), geometry)
            self.visible.append(incoming)
            incoming.show_without_activation()

        duration = self.ENTER_MS if incoming is not None else self.REFLOW_MS
        curve = QEasingCurve.Type.OutCubic if incoming is not None else QEasingCurve.Type.InOutCubic
        for popup in reversed(self.visible):
            bottom -= popup.height()
            x = max(geometry.left(), geometry.right() + 1 - self.MARGIN - popup.width())
            end = QPoint(x, bottom)
            if popup.pos() != end:
                self._add_motion(popup, end, geometry, duration, curve)
            bottom -= self.GAP
        if self.animation.animationCount():
            self.animation.start()

    @staticmethod
    def _place(popup, position, geometry):
        # Never clamp y at the top. An older card can be partially or fully
        # outside this work area and slide back when newer ones disappear.
        # An empty Qt mask would *remove* clipping on a neighbouring screen.
        rect = popup.rect()
        clip = geometry.translated(-position).intersected(rect)
        old_clip = geometry.translated(-popup.pos()).intersected(rect)
        if not old_clip.isEmpty() and not clip.contains(old_clip):
            overlap = old_clip.intersected(clip)
            popup.setMask(QRegion(overlap) if not overlap.isEmpty() else QRegion(-1, -1, 1, 1))
        popup.move(position)
        if clip == rect:
            if not popup.mask().isEmpty():
                popup.clearMask()
        else:
            mask = QRegion(clip) if not clip.isEmpty() else QRegion(-1, -1, 1, 1)
            if popup.mask() != mask:
                popup.setMask(mask)

    def _add_motion(self, popup, end, geometry, duration, curve):
        animation = QVariantAnimation()
        animation.setDuration(duration)
        animation.setEasingCurve(curve)
        animation.setStartValue(popup.pos())
        animation.setEndValue(end)

        animation.valueChanged.connect(lambda position: self._place(popup, position, geometry))
        self.animation.addAnimation(animation)
