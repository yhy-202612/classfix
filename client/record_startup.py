"""Record the native Windows application using an isolated, offline settings database."""
import os
import time
import subprocess
from unittest.mock import patch
import imageio_ffmpeg
from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication
from evetech import app

assert os.environ.get("GITHUB_ACTIONS") == "true"
app.Store(app.data_directory()).update_settings({"update_check": "0", "monitor_enabled": "0", "ui_material": "classic"})
captures = []

class RecordingSplash(app.StartupSplash):
    def begin(self, window):
        super().begin(window)
        r = self.geometry()
        w, h = 2*(r.width()//2), 2*(r.height()//2)
        print("Splash",r)
        capture = subprocess.Popen([imageio_ffmpeg.get_ffmpeg_exe(),"-hide_banner","-loglevel","error",
            "-f","gdigrab","-framerate","60","-draw_mouse","0","-offset_x",str(r.x()),"-offset_y",str(r.y()),
            "-video_size",f"{w}x{h}","-i","desktop","-an","-c:v","libx264","-preset","veryfast",
            "-pix_fmt","yuv420p","-crf","14","-movflags","+faststart","-y","startup.mp4"],stdin=subprocess.PIPE)
        captures.append(capture)

    def ready(self):
        super().ready()
        print("Ready",self.geometry(),"elapsed",self.clock.elapsed())
        self.finished.connect(self.on_finished)
        QTimer.singleShot(6000, lambda: QApplication.exit(4))

    def on_finished(self):
        print("Splash finished", self.clock.elapsed(), self.parentWidget().isVisible())
        assert self.parentWidget().isVisible()
        QTimer.singleShot(540, self.end_recording)

    @staticmethod
    def end_recording():
        captures[0].communicate(b"q",timeout=18)
        QApplication.quit()

try:
    with patch.object(app,"StartupSplash",RecordingSplash), patch.object(app,"motion_enabled",return_value=True), \
            patch.object(app.cloud,"load_cache",return_value={"fetched":time.time(),"payload":{}}):
        status = app.main()
finally:
    for capture in captures:
        if capture.poll() is None:
            capture.communicate(b"q", timeout=18)

assert len(captures)==1 and captures[0].returncode==0 and status == 0
