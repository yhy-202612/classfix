"""Analysis tests for the one-click equalizer calibration (no audio hardware)."""

from array import array
import math
import unittest

from evetech.calibrate import (SAMPLE_RATE, TONE_SECONDS, GAP_SECONDS, analyze_calibration,
                               measure_calibration, mono_int16, _round_half)
from evetech.equalizer import FREQUENCIES

SR = SAMPLE_RATE


def make_samples(levels=None, amplitude=0.25, sr=SR):
    """Synthesize 12 x (1.2 s sine + 0.3 s gap) with per-frequency gain offsets."""
    levels = levels or {}
    gap = int(round(sr * GAP_SECONDS))
    pcm = array("h")
    for freq in FREQUENCIES:
        gain = 10 ** (levels.get(freq, 0.0) / 20.0)
        frames = int(round(sr * TONE_SECONDS))
        phase = 2.0 * math.pi * freq / sr
        for i in range(frames):
            pcm.append(int(round(32767 * amplitude * gain * math.sin(phase * i))))
        pcm.extend([0] * gap)
    return pcm


class AnalysisTest(unittest.TestCase):
    def test_flat_response_gives_all_zero_bands(self):
        gains = analyze_calibration(make_samples(), SR, FREQUENCIES)
        self.assertEqual(gains, (0.0,) * len(FREQUENCIES))

    def test_quieter_band_asks_for_positive_gain(self):
        gains = analyze_calibration(make_samples({500: -6.0}), SR, FREQUENCIES)
        self.assertEqual(gains[FREQUENCIES.index(500)], 6.0)
        self.assertEqual(gains[FREQUENCIES.index(1000)], 0.0)
        self.assertEqual(gains[FREQUENCIES.index(2000)], 0.0)

    def test_boost_and_cut_are_clamped_with_a_lower_limit_for_low_bands(self):
        levels = {31: -15.0, 63: 12.0, 500: -15.0, 4000: 12.0, 8000: -10.0}
        gains = analyze_calibration(make_samples(levels, amplitude=0.15), SR, FREQUENCIES)
        self.assertEqual(gains[FREQUENCIES.index(31)], 6.0)
        self.assertEqual(gains[FREQUENCIES.index(63)], -6.0)
        self.assertEqual(gains[FREQUENCIES.index(500)], 9.0)
        self.assertEqual(gains[FREQUENCIES.index(4000)], -9.0)
        self.assertEqual(gains[FREQUENCIES.index(8000)], 9.0)

    def test_gains_round_to_half_db_steps(self):
        levels = {2000: -2.7, 4000: -2.8, 6000: -2.2}
        gains = analyze_calibration(make_samples(levels), SR, FREQUENCIES)
        self.assertEqual(gains[FREQUENCIES.index(2000)], 2.5)
        self.assertEqual(gains[FREQUENCIES.index(4000)], 3.0)
        self.assertEqual(gains[FREQUENCIES.index(6000)], 2.0)
        for gain in gains:
            self.assertEqual(gain * 2, round(gain * 2))
        self.assertEqual(_round_half(2.25), 2.5)
        self.assertEqual(_round_half(-2.25), -2.5)
        self.assertEqual(_round_half(0.24), 0.0)

    def test_silence_is_rejected(self):
        with self.assertRaises(ValueError):
            analyze_calibration(array("h", [0]) * (int(SR * (TONE_SECONDS + GAP_SECONDS)) * 12),
                                SR, FREQUENCIES)

    def test_reference_frequency_must_be_measured(self):
        with self.assertRaises(ValueError):
            analyze_calibration(make_samples(), SR, FREQUENCIES[:3])

    def test_measured_level_matches_the_sine_amplitude(self):
        levels = measure_calibration(make_samples(), SR, FREQUENCIES)
        expected = 20 * math.log10(0.25)
        for level in levels:
            self.assertAlmostEqual(level, expected, delta=0.2)

    def test_raw_pcm_bytes_are_accepted(self):
        samples = make_samples()
        from_bytes = analyze_calibration(samples.tobytes(), SR, FREQUENCIES)
        from_ints = analyze_calibration(samples, SR, FREQUENCIES)
        self.assertEqual(from_bytes, from_ints)

    def test_native_stereo_float_is_mixed_down_to_mono_int16(self):
        stereo = array("f", [0.5, 0.5, 0.25, 0.25])
        mono = array("h")
        mono.frombytes(mono_int16(stereo.tobytes(), 2, "float"))
        self.assertEqual(list(mono), [16384, 8192])
        interleaved = array("h", [1000, 3000, -1000, -3000])
        mono = array("h")
        mono.frombytes(mono_int16(interleaved.tobytes(), 2, "int16"))
        self.assertEqual(list(mono), [2000, -2000])


if __name__ == "__main__":
    unittest.main()
