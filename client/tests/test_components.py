import hashlib
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from evetech import components


class InstallerTest(unittest.TestCase):
    def test_only_launch_pinned_installer_and_no_silent_arguments(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            path = root / "tools" / components.APO_INSTALLER
            path.parent.mkdir()
            with (patch.object(components, "install_root", return_value=root),
                  patch.object(components.os, "startfile", create=True) as launch,
                  patch.object(components, "APO_SHA256", hashlib.sha256(b"vendor").hexdigest())):
                with self.assertRaises(OSError):
                    components.open_apo_installer()
                path.write_bytes(b"changed")
                with self.assertRaises(OSError):
                    components.open_apo_installer()
                launch.assert_not_called()
                path.write_bytes(b"vendor")
                components.open_apo_installer()
                launch.assert_called_once_with(str(path))
