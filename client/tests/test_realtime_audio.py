import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from evetech import apo, dsp
from evetech.equalizer import DSP_LIBRARY, Profile

A = "{11111111-2222-3333-4444-555555555555}"


class RealtimeTest(unittest.TestCase):
    def setUp(self):
        self.dir = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.path = self.dir / "config.txt"
        self.path.write_bytes(b"# unchanged\r\n")

    def test_realtime_parameters_and_roundtrip(self):
        p = Profile(realtime=True, speaker=True, depth=4, clarity=65, dynamics=100, balance=10)
        self.assertEqual(Profile.loads(p.dumps()), p)
        self.assertIn("EveTech.EQ/3", p.dumps())
        text = p.filters(A)
        self.assertNotIn("HPQ", text)
        self.assertIn("If: outputChannelCount == 2\r\nVSTPlugin: Library " + DSP_LIBRARY
                      + " Depth 0.04 Clarity 0.65 Control 1.00\r\nEndIf:", text)
        self.assertLess(text.index("VSTPlugin:"), text.index("Copy:"))
        applied = apo.Config.open(self.path).update(A, p)
        paused = applied.set_enabled(False)
        self.assertNotIn(b"VSTPlugin:", paused.raw)
        self.assertEqual(apo.Config.open(self.path).set_enabled(True).raw, applied.raw)
        self.assertEqual(applied.update(A, None).raw, b"# unchanged\r\n")

    def test_no_implicit_upgrade(self):
        for old in [Profile(), Profile(speaker=True)]:
            self.assertNotIn("realtime", old.dumps())
            self.assertNotIn("VSTPlugin", old.filters(A))
            self.assertEqual(old, Profile.loads(old.dumps()))
        dry = Profile(depth=23)
        self.assertEqual(Profile.loads(dry.dumps()), dry)
        self.assertNotIn("VSTPlugin:", dry.filters(A))

    def test_reject_invalid_values_and_injected_library(self):
        for key in ("clarity", "depth", "dynamics"):
            for number in (True, -1, 101, 1.25, "nan"):
                with self.assertRaises(ValueError):
                    Profile(**{key: number})
        with self.assertRaises(ValueError):
            Profile(realtime=1)
        applied = apo.Config.open(self.path).update(A, Profile(realtime=True))
        self.path.write_bytes(applied.raw.replace(DSP_LIBRARY.encode(), b"other.dll"))
        with self.assertRaises(ValueError):
            apo.Config.open(self.path)

    def test_deploy_once_verify_and_refuse_mismatched_existing_file(self):
        target = self.dir / DSP_LIBRARY
        def copy(src, dst):
            self.assertEqual(dst, target)
            dst.write_bytes(src.read_bytes())
        with patch.object(dsp, "_plugin_dir", return_value=self.dir), \
                patch.object(dsp, "_payload", return_value=b"packaged"), \
                patch.object(dsp, "_shell_copy", side_effect=copy) as send:
            dsp.ensure_installed()
            dsp.ensure_installed()
            target.write_bytes(b"unexpected")
            with self.assertRaises(OSError):
                dsp.ensure_installed()
            send.assert_called_once()
            self.assertEqual(target.read_bytes(), b"unexpected")
