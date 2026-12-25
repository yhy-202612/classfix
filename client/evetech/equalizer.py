"""Device-independent settings and Equalizer APO's text filter format."""

from bisect import bisect_right
from dataclasses import asdict, dataclass
from functools import cached_property
import json
import math
import re


FREQUENCIES = (31, 63, 125, 250, 500, 1000, 2000, 3000, 4000, 6000, 8000, 16000)
PRESETS = {
    "平直": (0,) * 12,
    "清晰人声": (-5, -4, -2, -1, 0, 1, 3, 4, 3, 1, 0, -1),
    "低音增强": (6, 5, 4, 2, 0, -1, -1, 0, 0, 1, 1, 0),
    "音乐": (4, 5, 3, 1, -1, -2, -1, 0, 2, 3, 4, 2),
    "影院": (5, 6, 4, 0, -2, -1, 2, 3, 1, 1, 3, 4),
    "柔和": (-2, 0, 2, 3, 2, 1, 0, -1, -2, -3, -4, -5),
}
GUID = re.compile(r"\{[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\}", re.I)
FORMAT = "EveTech.EQ/1"
SPEAKER_FORMAT = "EveTech.EQ/2"
REALTIME_FORMAT = "EveTech.EQ/3"
REALTIME_FIELDS = ("realtime", "depth", "clarity", "dynamics")
DSP_LIBRARY = "EveTechDSP1.dll"
SPEAKER_FIELDS = ("speaker", "warmth", "presence")
PLOT_HZ = tuple(20 * 10**(i/80) for i in range(241))


@dataclass(frozen=True)
class Filter:
    """One APO parametric stage. Prediction uses the same Fc, Q and dB."""
    kind: str
    hz: int
    q: float
    gain: float = 0.

    def command(self):
        gain = "" if self.kind == "HPQ" else f" Gain {self.gain:.1f} dB"
        return f"Filter: ON {self.kind} Fc {self.hz} Hz{gain} Q {self.q}"

    def response(self, hz):
        # Bilinear transform of the high pass and peaking biquads at 48 kHz.
        x2 = (math.tan(math.pi * hz / 48000) / math.tan(math.pi * self.hz / 48000)) ** 2
        base = (1 - x2)**2
        damp = x2 / self.q**2
        if self.kind == "HPQ":
            return 10 * math.log10(x2*x2 / (base + damp))
        a2 = 10 ** (self.gain / 20)
        return 10 * math.log10((base + damp*a2) / (base + damp/a2))


@dataclass(frozen=True)
class Profile:
    bands: tuple = PRESETS["平直"]
    bass_on: bool = False
    bass: float = 4.0
    balance: int = 0
    gain: float = 0.0
    protect: bool = True
    speaker: bool = False
    warmth: float = 3.
    presence: float = 1.5
    realtime: bool = False
    depth: int = 55
    clarity: int = 40
    dynamics: int = 50

    def __post_init__(self):
        def within(value, low, high, scale):
            return (type(value) in (float, int) and low <= value <= high
                    and round(value * scale) == value * scale)

        if (not isinstance(self.bands, tuple) or len(self.bands) != len(FREQUENCIES)
                or not all(within(v, -12, 12, 2) for v in self.bands)
                or not within(self.bass, 0, 15, 10) or not within(self.gain, -20, 12, 10)
                or not within(self.balance, -100, 100, 1)
                or (self.protect and self.gain > 0)
                or not within(self.warmth, -3, 5, 2)
                or not within(self.presence, -3, 4, 2)
                or type(self.realtime) is not bool
                or any(type(n) is not int or not 0 <= n <= 100
                       for n in (self.depth, self.clarity, self.dynamics))
                or type(self.speaker) is not bool
                or type(self.bass_on) is not bool or type(self.protect) is not bool):
            raise ValueError("调节参数超出范围或精度不正确。")

    @cached_property
    def stages(self):
        if not self.speaker:
            return ()
        # Keep excursion out of the sub-bass, add weight to kick/bass harmonics,
        # tame boxiness and leave room around consonants. No stereo assumptions.
        return (
            # Keep the original bass available for harmonic synthesis.
            *((Filter("HPQ", 88, 0.7071),) if not self.realtime else ()),
            Filter("PK", 175, 0.95, self.warmth),
            Filter("PK", 430, 1.15, -2.0),
            Filter("PK", 2050, 0.85, self.presence),
            Filter("PK", 4100, 1.45, -1.5),
            Filter("PK", 9000, 0.85, 1.0),
        )

    @cached_property
    def headroom(self):
        if self.speaker:
            # Evaluate the combined curve, including exact graphic EQ corners.
            # Peaks in different bands do not sum. Reserve an extra 0.6 dB.
            peak = max(self._shape(hz) for hz in PLOT_HZ + FREQUENCIES)
            return max(0, math.ceil(peak * 10 + 6) / 10)
        # Preserve v1 byte-for-byte: Config.open checks the full generated block.
        boost = max(0, max(self.bands)) + (self.bass if self.bass_on else 0)
        return math.ceil(round(boost * 10, 8)) / 10

    @property
    def preamp(self):
        return round(self.gain - self.headroom, 1) if self.protect else self.gain

    def _shape(self, hz):
        """Estimated mono transfer before balance, for a 48 kHz playback stream."""
        if not 0 < hz < 24000:
            raise ValueError("频率超出可显示范围。")
        i = bisect_right(FREQUENCIES, hz)
        if i == 0 or i == len(FREQUENCIES):
            gain = self.bands[0 if i == 0 else -1]
        else:
            low, high = FREQUENCIES[i-1:i+1]
            t = math.log(hz / low) / math.log(high / low)
            gain = (1-t)*self.bands[i-1] + t*self.bands[i]
        if self.bass_on and self.bass:
            # Bilinear transform of the same 120 Hz, Q=0.7071 low shelf as LSC.
            a = 10 ** (self.bass / 40)
            x2 = (math.tan(math.pi * hz / 48000) / math.tan(math.pi * 120 / 48000)) ** 2
            damping = a * x2 / .7071**2
            gain += 10 * math.log10(a*a * ((a-x2)**2 + damping) / ((1-a*x2)**2 + damping))
        return gain + sum(stage.response(hz) for stage in self.stages)

    def response_db(self, hz):
        return self._shape(hz) + self.preamp

    def response_plot(self):
        # Uniform spacing in log frequency. Both renderers use these exact values.
        values = [round(self.response_db(hz), 2) for hz in PLOT_HZ]
        low = min(-12, math.floor(min(values)/6)*6)
        high = max(6, math.ceil(max(values)/6)*6)
        return dict(low=low, high=high, values=values)

    def dumps(self):
        fields = asdict(self)
        version = REALTIME_FORMAT
        if not self.realtime and (self.depth, self.clarity, self.dynamics) == (55, 40, 50):
            version = SPEAKER_FORMAT
            for name in REALTIME_FIELDS:
                fields.pop(name)
            if not self.speaker and self.warmth == 3 and self.presence == 1.5:
                version = FORMAT
                for name in SPEAKER_FIELDS:
                    fields.pop(name)
        return json.dumps({"format": version, **fields},
                          separators=(",", ":"))

    @classmethod
    def loads(cls, raw):
        try:
            obj = json.loads(raw)
            version = obj.pop("format") if isinstance(obj, dict) else None
            keys = cls.__dataclass_fields__.keys()
            if version != REALTIME_FORMAT:
                keys = keys - set(REALTIME_FIELDS)
            if version == FORMAT:
                keys = keys - set(SPEAKER_FIELDS)
            if (version not in (FORMAT, SPEAKER_FORMAT, REALTIME_FORMAT) or obj.keys() != keys
                    or not isinstance(obj["bands"], list)):
                raise ValueError
            return cls(**{**obj, "bands": tuple(obj["bands"])})
        except (TypeError, KeyError, ValueError, RecursionError) as exc:
            raise ValueError("请选择有效的 EveTech 均衡器配置文件。") from exc

    def filters(self, device):
        if not GUID.fullmatch(device):
            raise ValueError("输出设备标识无效。")
        lines = [f"Device: {device}", "Channel: all", f"Preamp: {self.preamp:.1f} dB"]
        if any(self.bands):
            points = (f"{hz} {db:.1f}" for hz, db in zip(FREQUENCIES, self.bands))
            lines.append("GraphicEQ: " + "; ".join(points))
        if self.bass_on and self.bass:
            lines.append(f"Filter: ON LSC Fc 120 Hz Gain {self.bass:.1f} dB Q 0.7071")
        lines.extend(stage.command() for stage in self.stages)
        if self.realtime:
            # The dynamics link both channels. Never process a surround pair
            # as if it were the entire programme (especially center and LFE).
            lines += ["If: outputChannelCount == 2",
                      f"VSTPlugin: Library {DSP_LIBRARY} Depth {self.depth/100:.2f} "
                      f"Clarity {self.clarity/100:.2f} Control {self.dynamics/100:.2f}",
                      "EndIf:"]
        if self.balance:
            left = 1 - max(0, self.balance) / 100
            right = 1 + min(0, self.balance) / 100
            lines += ["If: outputChannelCount == 2",
                      f"Copy: L={left:.6f}*L R={right:.6f}*R", "EndIf:"]
        lines.append("Device: all")
        return "\r\n".join(lines) + "\r\n"
