"""Keep the animation strip and shipped glass app in sync with the native pages."""
import ast
import re
import unittest
from pathlib import Path

from evetech.ui.window import HEADER_ROUTES, MODULES, NAV


class GlassRoutesTest(unittest.TestCase):
    def test_all_pages_are_in_animation_order_in_source_and_distribution(self):
        expected = [key for key, _ in NAV if key in HEADER_ROUTES]
        expected.extend(key for key, _, _ in MODULES)
        self.assertCountEqual(expected, [key for key, _ in NAV])
        root = Path(__file__).resolve().parents[1] / "examples"
        for filename in ("workbench.tsx", "controls.html"):
            with self.subTest(filename=filename):
                text = (root / filename).read_text(encoding="utf-8")
                arrays = re.findall(r"""\[\s*['"]settings['"]\s*,\s*['"]modules['"][^\[\]]*\]""", text)
                self.assertIn(expected, [ast.literal_eval(value) for value in arrays])
