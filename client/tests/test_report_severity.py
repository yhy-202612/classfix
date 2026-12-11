import unittest

from PySide6.QtWidgets import QApplication, QLabel, QVBoxLayout, QWidget

from evetech.model import SEVERITY_COLORS, Finding, Report, severity_of, sort_findings
from evetech.ui.report import display_report, finding_row


class SeverityTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_priority_maps_to_three_levels(self):
        self.assertEqual(severity_of(1), "high")
        self.assertEqual(severity_of(5), "high")
        self.assertEqual(severity_of(6), "medium")
        self.assertEqual(severity_of(20), "medium")
        self.assertEqual(severity_of(21), "low")
        self.assertEqual(severity_of("39"), "low")
        self.assertEqual(severity_of(None), "low")
        self.assertEqual(severity_of("bogus"), "low")

    def test_finding_row_carries_colour_and_badge(self):
        for priority, level, badge in ((2, "high", "优先处理"), (8, "medium", "需要确认"),
                                       (39, "low", "参考建议")):
            with self.subTest(priority=priority):
                row = finding_row(Finding("标题", "依据", "建议", "已检测", priority))
                self.assertEqual(row.property("severity"), level)
                texts = [item.text() for item in row.findChildren(QLabel)]
                self.assertIn(badge, texts)
                self.assertIn("已检测", texts)
                styles = " ".join(item.styleSheet() for item in row.findChildren(QWidget)
                                  if item.styleSheet())
                self.assertIn(SEVERITY_COLORS[level], styles)

    def test_report_shows_legend_and_one_row_per_finding(self):
        report = Report("audio", "声音诊断", [], sort_findings([
            Finding("低优先", "e1", "a1", "待验证", 39),
            Finding("高优先", "e2", "a2", "已检测", 1),
        ]))
        host = QWidget()
        layout = QVBoxLayout(host)
        display_report(layout, report)
        texts = [item.text() for item in host.findChildren(QLabel)]
        self.assertIn("原因与建议（按优先顺序）", texts)
        self.assertTrue(any("红＝优先处理" in text for text in texts))
        self.assertIn("高优先", texts)
        self.assertIn("低优先", texts)
        self.assertEqual(texts.count("优先处理"), 1)
        self.assertEqual(texts.count("参考建议"), 1)

    def test_history_style_report_without_interaction_still_uses_colours(self):
        report = Report("check", "课前巡检", [], [Finding("待确认", "e", "a", "有检测依据", 18)])
        host = QWidget()
        display_report(QVBoxLayout(host), report, expanded=(), on_toggle=None)
        self.assertTrue(any("需要确认" == item.text() for item in host.findChildren(QLabel)))
