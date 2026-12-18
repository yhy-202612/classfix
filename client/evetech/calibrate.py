"""One-click equalizer calibration.

Play 12 sine tones through the default output device, record the default
microphone, and convert the measured per-band level into graphic-EQ gains.
The analysis is pure Python (no numpy) and does not import Qt at module level,
so unit tests can run without audio hardware.
"""

from array import array
import math
import time

from .equalizer import FREQUENCIES


SAMPLE_RATE = 48000
TONE_SECONDS = 1.2
GAP_SECONDS = 0.3
SKIP_SECONDS = 0.2         # ignore the attack and device start-up delay
WINDOW_SECONDS = 1.0       # whole seconds: every test frequency is an exact Goertzel bin
BAND_SECONDS = TONE_SECONDS + GAP_SECONDS
TONE_AMPLITUDE = 10 ** (-12 / 20)   # about -12 dBFS
SILENCE_DBFS = -75.0
REFERENCE_HZ = 1000
LOW_BANDS = (31, 63)
LOW_LIMIT_DB = 6.0


class CalibrationError(Exception):
    """A calibration failure with a message that can be shown to the user."""


class Cancelled(Exception):
    """Raised while the recording worker is being cancelled."""


def _pcm_samples(samples):
    if isinstance(samples, (bytes, bytearray, memoryview)):
        raw = bytes(samples)
        if len(raw) % 2:
            raw = raw[:-1]
        pcm = array("h")
        pcm.frombytes(raw)
        return pcm
    return samples


def _goertzel_amplitude(window, sr, freq):
    """Amplitude of one frequency in 16-bit sample units.

    With a 1 second window every FREQUENCIES entry is an integer number of
    cycles, so the Goertzel bin has no scalloping loss and the single-sided
    amplitude is simply 2 * |X| / N.
    """
    n = len(window)
    if n <= 0:
        return 0.0
    coeff = 2.0 * math.cos(2.0 * math.pi * freq / sr)
    s1 = s2 = 0.0
    for value in window:
        s0 = float(value) + coeff * s1 - s2
        s2, s1 = s1, s0
    power = s1 * s1 + s2 * s2 - coeff * s1 * s2
    return 2.0 * math.sqrt(max(0.0, power)) / n


def measure_calibration(samples, sr=SAMPLE_RATE, freqs=FREQUENCIES):
    """Return measured dBFS per band, in the order of ``freqs``.

    The recording is split into one 1.2 s tone + 0.3 s gap segment per band.
    Inside each segment the first 200 ms are skipped and the highest-energy
    1 second window is measured (a sliding search tolerates device latency).
    """
    freqs = tuple(freqs)
    if not freqs:
        raise ValueError("没有待测频点。")
    if sr <= 0:
        raise ValueError("采样率无效。")
    samples = _pcm_samples(samples)
    segment_length = int(round(sr * BAND_SECONDS))
    skip = int(round(sr * SKIP_SECONDS))
    window = int(round(sr * WINDOW_SECONDS))
    step = max(1, int(round(sr * 0.05)))
    needed = segment_length * len(freqs)
    if len(samples) < needed:
        raise ValueError("录音长度不足，无法完成 %d 个频点的分析。" % len(freqs))

    levels = []
    for index, freq in enumerate(freqs):
        segment = samples[index * segment_length:(index + 1) * segment_length]
        prefix = [0.0] * (len(segment) + 1)
        total = 0.0
        for position, value in enumerate(segment):
            total += float(value) * float(value)
            prefix[position + 1] = total
        if skip + window > len(segment):
            raise ValueError("录音长度不足，无法分析 %d Hz。" % freq)
        best_start = skip
        best_energy = -1.0
        start = skip
        while start + window <= len(segment):
            energy = prefix[start + window] - prefix[start]
            if energy > best_energy:
                best_energy = energy
                best_start = start
            start += step
        amplitude = _goertzel_amplitude(segment[best_start:best_start + window], sr, freq)
        if best_energy <= 0.0 or amplitude <= 0.0:
            raise ValueError(
                "没有录到测试音（%d Hz 太弱）。请检查系统音量、播放设备和麦克风后重试。" % freq)
        level = 20.0 * math.log10(max(amplitude / 32768.0, 1e-12))
        if level < SILENCE_DBFS:
            raise ValueError(
                "没有录到测试音（%d Hz 太弱）。请检查系统音量、播放设备和麦克风后重试。" % freq)
        levels.append(level)
    return tuple(levels)


def _round_half(value):
    """Round to the nearest 0.5 dB, halves away from zero."""
    return math.copysign(math.floor(abs(value) * 2.0 + 0.5) / 2.0, value)


def analyze_calibration(samples, sr, freqs=FREQUENCIES, ref_freq=REFERENCE_HZ,
                        max_boost=9.0, max_cut=9.0):
    """Turn a calibration recording into 12 graphic-EQ gains (0.5 dB steps).

    ``ref_freq`` (1 kHz by default) is the 0 dB reference: a band measured
    6 dB below it asks for +6 dB.  Using the reference makes the result
    independent of playback volume and microphone sensitivity.  All bands are
    clamped to +/-max_boost/+/-max_cut; 31 Hz and 63 Hz are never boosted or
    cut by more than 6 dB.
    """
    freqs = tuple(freqs)
    if ref_freq not in freqs:
        raise ValueError("参照频率 %s Hz 不在待测频点中。" % ref_freq)
    levels = measure_calibration(samples, sr, freqs)
    reference = levels[freqs.index(ref_freq)]
    gains = []
    for freq, level in zip(freqs, levels):
        low = freq in LOW_BANDS
        boost = min(float(max_boost), LOW_LIMIT_DB) if low else float(max_boost)
        cut = min(float(max_cut), LOW_LIMIT_DB) if low else float(max_cut)
        gain = max(-cut, min(boost, reference - level))
        gain = _round_half(gain)
        gains.append(0.0 if gain == 0 else gain)
    return tuple(gains)


def mono_int16(data, channels, kind):
    """Convert interleaved PCM bytes (uint8/int16/int32/float) to mono int16.

    Qt/WASAPI often exposes a microphone only in its native format (for
    example 48 kHz stereo float).  Calibration still analyses 48 kHz mono
    16-bit PCM, so the captured bytes are averaged across channels and scaled
    here; this keeps the public analysis input format stable.
    """
    channels = int(channels)
    if channels < 1:
        raise ValueError("声道数无效。")
    raw = bytes(data)
    if kind == "uint8":
        usable = len(raw) - len(raw) % channels
        values = [b - 128 for b in raw[:usable]]
        scale = 32767.0 / 128.0
    elif kind == "int16":
        usable = len(raw) - len(raw) % (2 * channels)
        pcm = array("h")
        pcm.frombytes(raw[:usable])
        values = pcm
        scale = 1.0
    elif kind == "int32":
        usable = len(raw) - len(raw) % (4 * channels)
        pcm = array("i")
        pcm.frombytes(raw[:usable])
        values = pcm
        scale = 32768.0 / 2147483648.0
    elif kind == "float":
        usable = len(raw) - len(raw) % (4 * channels)
        pcm = array("f")
        pcm.frombytes(raw[:usable])
        values = pcm
        scale = 32767.0
    else:
        raise ValueError("不支持的录音采样格式。")
    mono = array("h")
    for offset in range(0, len(values) - channels + 1, channels):
        average = sum(values[offset:offset + channels]) / channels
        value = int(round(average * scale))
        mono.append(max(-32768, min(32767, value)))
    return mono.tobytes()


def tone_band(freq, sr=SAMPLE_RATE, channels=1):
    """One 1.2 s fade-in/out sine at ``freq`` plus a 0.3 s silence gap."""
    frames = int(round(sr * TONE_SECONDS))
    gap = int(round(sr * GAP_SECONDS))
    fade = max(1, int(round(sr * 0.01)))
    pcm = array("h")
    phase = 2.0 * math.pi * freq / sr
    for i in range(frames):
        if i < fade:
            envelope = i / fade
        elif i >= frames - fade:
            envelope = (frames - 1 - i) / fade
        else:
            envelope = 1.0
        value = int(round(32767 * TONE_AMPLITUDE * envelope * math.sin(phase * i)))
        for _ in range(channels):
            pcm.append(value)
    pcm.extend([0] * (gap * channels))
    if channels > 1:
        return _interleaved_bytes(pcm)
    return pcm.tobytes()


def _interleaved_bytes(pcm):
    # array("h") is already interleaved because tone_band appends each frame
    # once per channel.
    return pcm.tobytes()


def record_calibration(progress=None, cancel=None, freqs=FREQUENCIES, sr=SAMPLE_RATE):
    """Play the tones and return raw 16-bit mono PCM from the default microphone.

    Must run in a thread with a Qt event loop (the UI starts a QThread and calls
    this from ``run()``).  ``progress(index, total, freq)`` is called when the
    band at ``index`` (1-based) starts.  ``cancel`` is an optional
    ``threading.Event``.  Raises CalibrationError or Cancelled.
    """
    try:
        from PySide6.QtCore import QEventLoop, QTimer
        from PySide6.QtMultimedia import (QAudio, QAudioFormat, QAudioSink,
                                          QAudioSource, QMediaDevices)
    except ImportError as exc:
        raise CalibrationError(
            "当前运行环境缺少 QtMultimedia（PySide6-Addons），无法录音校准。") from exc

    freqs = tuple(freqs)
    output = QMediaDevices.defaultAudioOutput()
    if output.isNull():
        raise CalibrationError("未检测到可用的播放设备（扬声器/耳机）。请连接后重试。")
    microphone = QMediaDevices.defaultAudioInput()
    if microphone.isNull():
        raise CalibrationError("未检测到可用的麦克风（输入设备）。请连接麦克风后重试。")

    fmt_in = QAudioFormat()
    fmt_in.setSampleRate(sr)
    fmt_in.setChannelCount(1)
    fmt_in.setSampleFormat(QAudioFormat.SampleFormat.Int16)
    if not microphone.isFormatSupported(fmt_in):
        # Shared-mode WASAPI microphones are commonly exposed only as 48 kHz
        # stereo float.  Request a supported 48 kHz format and convert to mono
        # int16 before analysis instead of rejecting the default device.
        candidates = [(1, QAudioFormat.SampleFormat.Int16), (2, QAudioFormat.SampleFormat.Int16),
                      (2, QAudioFormat.SampleFormat.Float), (1, QAudioFormat.SampleFormat.Float),
                      (2, QAudioFormat.SampleFormat.Int32), (1, QAudioFormat.SampleFormat.Int32),
                      (2, QAudioFormat.SampleFormat.UInt8), (1, QAudioFormat.SampleFormat.UInt8)]
        chosen = None
        for channels, sample_format in candidates:
            candidate = QAudioFormat()
            candidate.setSampleRate(sr)
            candidate.setChannelCount(channels)
            candidate.setSampleFormat(sample_format)
            if microphone.isFormatSupported(candidate):
                chosen = candidate
                break
        if chosen is None:
            preferred = microphone.preferredFormat()
            if preferred.sampleRate() == sr and preferred.channelCount() >= 1:
                chosen = preferred
        if chosen is None:
            raise CalibrationError(
                "默认麦克风不支持 48 kHz 录音。请在 Windows 声音设置中选择其它输入设备后重试。")
        fmt_in = chosen
    kind_map = {
        QAudioFormat.SampleFormat.UInt8: "uint8",
        QAudioFormat.SampleFormat.Int16: "int16",
        QAudioFormat.SampleFormat.Int32: "int32",
        QAudioFormat.SampleFormat.Float: "float",
    }
    input_kind = kind_map.get(fmt_in.sampleFormat())
    if input_kind is None:
        raise CalibrationError("默认麦克风使用了不支持的录音采样格式。")
    fmt_out = QAudioFormat()
    fmt_out.setSampleRate(sr)
    fmt_out.setSampleFormat(QAudioFormat.SampleFormat.Int16)
    fmt_out.setChannelCount(2)
    if not output.isFormatSupported(fmt_out):
        fmt_out.setChannelCount(1)
        if not output.isFormatSupported(fmt_out):
            raise CalibrationError(
                "默认播放设备不支持 48 kHz、16 位输出。请在 Windows 声音设置中选择其它播放设备后重试。")
    channels = fmt_out.channelCount()

    bands = [tone_band(freq, sr, channels) for freq in freqs]
    pcm = b"".join(bands)
    if not pcm:
        raise CalibrationError("没有可播放的测试音。")

    sink = QAudioSink(output, fmt_out)
    recorder = QAudioSource(microphone, fmt_in)
    captured = bytearray()
    loop = QEventLoop()
    state = {"error": None, "done": False, "cancelled": False}
    timer = QTimer()
    timer.setInterval(25)
    in_device = None
    out_device = None
    started = [None]
    position = [0]
    last_band = [0]
    drain_since = [None]
    chunk = max(1, int(sr * channels * 2 * 0.05))   # ~50 ms of output

    def abort(message):
        if state["error"] is None:
            state["error"] = message
        loop.quit()

    def read_available():
        try:
            available = in_device.bytesAvailable()
            if available > 0:
                data = in_device.read(min(int(available), 16384))
                if data:
                    captured.extend(bytes(data))
        except Exception as exc:   # pragma: no cover - audio hardware path
            abort("读取麦克风失败：" + str(exc))

    def check_error():
        if recorder.error() != QAudio.Error.NoError:
            abort("麦克风读取中断（可能被系统或隐私设置停用）。请检查 Windows 麦克风权限后重试。")
            return False
        return True

    def tick():
        try:
            if cancel is not None and cancel.is_set():
                state["cancelled"] = True
                loop.quit()
                return
            if not check_error():
                return
            if started[0] is None:
                started[0] = time.monotonic()
            elapsed = time.monotonic() - started[0]
            total = len(freqs)
            current = min(total, int(elapsed / BAND_SECONDS) + 1)
            if progress is not None and current != last_band[0]:
                last_band[0] = current
                progress(current, total, freqs[current - 1])
            read_available()
            while position[0] < len(pcm):
                free = max(0, int(sink.bytesFree()))
                if free <= 0:
                    break
                take = min(chunk, free, len(pcm) - position[0])
                written = out_device.write(pcm[position[0]:position[0] + take])
                if written is None or written < 0:
                    abort("播放测试音失败。请检查播放设备与系统音量。")
                    return
                if written == 0:
                    break
                position[0] += written
            if position[0] >= len(pcm) and sink.state() == QAudio.State.IdleState:
                if drain_since[0] is None:
                    drain_since[0] = time.monotonic()
                elif time.monotonic() - drain_since[0] >= 0.35:
                    state["done"] = True
                    loop.quit()
                    return
            else:
                drain_since[0] = None
            if elapsed > total * BAND_SECONDS + 12.0:
                abort("校准录音超时。请检查播放设备和麦克风是否正常工作。")
        except Exception as exc:   # pragma: no cover - audio hardware path
            abort("校准录音失败：" + str(exc))

    timer.timeout.connect(tick)
    try:
        out_device = sink.start()
        if out_device is None or sink.error() != QAudio.Error.NoError:
            raise CalibrationError("无法启动播放设备。请检查系统音量和音频驱动后重试。")
        in_device = recorder.start()
        if in_device is None or recorder.error() != QAudio.Error.NoError:
            raise CalibrationError(
                "无法访问麦克风（可能被 Windows 隐私设置禁止）。请在 设置 → 隐私和安全性 → 麦克风 中允许桌面应用使用麦克风后重试。")
        in_device.readyRead.connect(read_available)
        timer.start()
        loop.exec()
    finally:
        timer.stop()
        timer.timeout.disconnect(tick)
        if in_device is not None:
            try:
                in_device.readyRead.disconnect(read_available)
            except (RuntimeError, TypeError):
                pass
        try:
            recorder.stop()
        except Exception:
            pass
        try:
            sink.stop()
        except Exception:
            pass
    if state["cancelled"]:
        raise Cancelled()
    if state["error"]:
        raise CalibrationError(state["error"])
    if not state["done"]:
        raise CalibrationError("校准录音未完成。请检查系统音量和麦克风后重试。")
    return mono_int16(captured, fmt_in.channelCount(), input_kind)
