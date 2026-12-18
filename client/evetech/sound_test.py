"""Software-side speaker test: play a tone and read Windows' output peak meter."""

import math
import os
import struct
import sys
import tempfile
import wave
from pathlib import Path

TONE_SECONDS = 4.0
MUSIC_SECONDS = 10.0
MUSIC_FILENAME = "sound-test-music.wav"
TONE_FREQUENCY = 523.25
TONE_AMPLITUDE = 0.32
SAMPLE_RATE = 44100


def tone_path():
    return Path(tempfile.gettempdir()) / "EveTech-sound-test.wav"


def music_path():
    """Return the bundled CC0 test music, or an explicit local override."""
    override = os.environ.get("EVETECH_SOUND_TEST_MUSIC")
    if override:
        path = Path(override).expanduser()
        if path.is_file():
            return path
    base = Path(sys.executable).parent if getattr(sys, "frozen", False) else Path(__file__).resolve().parents[1]
    for candidate in (base / "assets" / MUSIC_FILENAME, base.parent / "assets" / MUSIC_FILENAME):
        if candidate.is_file():
            return candidate
    return None


def generate_tone(path=None, seconds=TONE_SECONDS, frequency=TONE_FREQUENCY,
                  amplitude=TONE_AMPLITUDE, sample_rate=SAMPLE_RATE):
    """Write a short, softly faded sine tone used for the speaker check."""
    path = Path(path or tone_path())
    frames = max(1, int(seconds * sample_rate))
    fade = max(1, int(0.04 * sample_rate))
    samples = bytearray()
    for index in range(frames):
        envelope = min(1.0, index / fade, (frames - 1 - index) / fade)
        value = int(32767 * amplitude * envelope * math.sin(2 * math.pi * frequency * index / sample_rate))
        samples += struct.pack("<h", value)
    with wave.open(str(path), "wb") as stream:
        stream.setnchannels(1)
        stream.setsampwidth(2)
        stream.setframerate(sample_rate)
        stream.writeframes(bytes(samples))
    return path


class TonePlayer:
    """Play a local file; WAV uses winsound on Windows so the tone always sounds."""

    def __init__(self, parent=None):
        self._player = None
        self._audio = None
        self._qt = False
        self._winsound = False
        try:
            from PySide6.QtCore import QUrl
            from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer
        except ImportError:
            QUrl = None
        else:
            self._player = QMediaPlayer(parent)
            self._audio = QAudioOutput(parent)
            self._player.setAudioOutput(self._audio)
            self._audio.setVolume(0.85)
            self._QUrl = QUrl
            self._qt = True
        if sys.platform == "win32":
            try:
                import winsound
            except ImportError:
                pass
            else:
                self._winsound = True

    @property
    def available(self):
        return self._qt or self._winsound

    def play(self, path):
        path = Path(path)
        # 生成的测试音是标准 PCM WAV，winsound 不依赖 Qt 插件，最稳妥。
        if self._winsound and path.suffix.casefold() == ".wav":
            import winsound
            winsound.PlaySound(str(path), winsound.SND_FILENAME | winsound.SND_ASYNC | winsound.SND_NODEFAULT)
            return
        if self._qt:
            self._player.stop()
            self._player.setSource(self._QUrl.fromLocalFile(str(path)))
            self._player.play()
            return
        if self._winsound:
            import winsound
            winsound.PlaySound(str(path), winsound.SND_FILENAME | winsound.SND_ASYNC | winsound.SND_NODEFAULT)

    def stop(self):
        if self._winsound:
            try:
                import winsound
                winsound.PlaySound(None, winsound.SND_PURGE)
            except OSError:
                pass
        if self._qt:
            self._player.stop()
            self._player.setSource(self._QUrl())


class PeakMeter:
    """Read the default output's peak level through IAudioMeterInformation."""

    _IID = "{C02216F6-8C67-4B5B-9D00-D008E73E0064}"

    def __init__(self):
        self._meter = None
        self._comtypes = None
        if sys.platform != "win32":
            return
        try:
            import comtypes
            from ctypes import POINTER, c_float, c_uint32
            from comtypes import CLSCTX_ALL, COMMETHOD, GUID, HRESULT, IUnknown
            from pycaw.utils import AudioUtilities
        except ImportError:
            return

        iid = self._IID

        class IAudioMeterInformation(IUnknown):
            _iid_ = GUID(iid)
            _methods_ = (
                COMMETHOD([], HRESULT, "GetPeakValue", (["out"], POINTER(c_float), "pfPeak")),
                COMMETHOD([], HRESULT, "GetMeteringChannelCount", (["out"], POINTER(c_uint32), "count")),
                COMMETHOD([], HRESULT, "GetChannelsPeakValues",
                          (["in"], c_uint32, "count"), (["out"], POINTER(c_float), "values")),
                COMMETHOD([], HRESULT, "QueryHardwareSupport", (["out"], POINTER(c_uint32), "mask")),
            )

        try:
            comtypes.CoInitialize()
            self._comtypes = comtypes
            device = AudioUtilities.GetSpeakers()
            if device is None:
                return
            interface = device._dev.Activate(IAudioMeterInformation._iid_, CLSCTX_ALL, None)
            self._meter = interface.QueryInterface(IAudioMeterInformation)
        except Exception:
            self._meter = None

    def read(self):
        """Return peak level 0.0–1.0, or None when it cannot be read."""
        if self._meter is None:
            return None
        try:
            return max(0.0, min(1.0, float(self._meter.GetPeakValue())))
        except Exception:
            return None

    def close(self):
        self._meter = None
        if self._comtypes is not None:
            try:
                self._comtypes.CoUninitialize()
            except Exception:
                pass
            self._comtypes = None


def read_peak():
    """One-shot peak read; convenience for callers that do not keep a meter."""
    meter = PeakMeter()
    try:
        return meter.read()
    finally:
        meter.close()
