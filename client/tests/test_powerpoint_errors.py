import ctypes
import unittest
from unittest.mock import patch

from evetech.powerpoint_errors import OfficeLabels, _classify, read_powerpoint_errors


class PowerPointMediaErrorTest(unittest.TestCase):
    def test_keeps_literal_localized_media_error_text(self):
        message = "PowerPoint 无法播放媒体。\n可能缺少所需的编解码器。"
        english = "Cannot play media."
        with patch("evetech.powerpoint_errors._native_dialogs",
                   return_value=[(1, 10, "Microsoft PowerPoint", [message]),
                                 (2, 10, "Microsoft PowerPoint", [english])]):
            errors = read_powerpoint_errors()
        self.assertEqual(tuple(item.text for item in errors), (message, english))
        self.assertTrue(all(item.media for item in errors))

    def test_records_open_save_print_and_unknown_text_but_not_ordinary_prompts(self):
        with patch("evetech.powerpoint_errors._native_dialogs",
                   return_value=[(1, 10, "插入视频", ["无法打开此演示文稿。", "视频文件"]),
                                 (2, 10, "Microsoft PowerPoint", ["Cannot save the presentation."]),
                                 (3, 10, "Microsoft PowerPoint", ["无法打印此文件。"]),
                                 (4, 10, "Microsoft PowerPoint", ["出现了意外错误。", "0x80004005"]),
                                 (5, 10, "Microsoft PowerPoint", ["是否保存更改？", "不保存则更改会丢失。"]),
                                 (6, 10, "Microsoft PowerPoint", ["You are in Protected View."]),
                                 (7, 10, "Microsoft PowerPoint", ["正在播放媒体。"])]):
            errors = read_powerpoint_errors()
        self.assertEqual([e.hwnd for e in errors], [1, 2, 3, 4])
        self.assertFalse(any(e.media for e in errors))
        self.assertIn("保存", errors[1].title)
        self.assertIn("打印", errors[2].title)
        self.assertEqual(errors[3].text, "出现了意外错误。\n0x80004005")

    def test_open_failures_have_specific_local_hints(self):
        cases = [
            (r"PowerPoint 发现 D:\视频课件\一.二.pptx 中的内容有问题。PowerPoint 可以尝试修复演示文稿。", "下载不完整", "打开并修复"),
            ("PowerPoint can't open this file in Protected View.", "受保护", "管理员"),
            ("PowerPoint 无法打开文件，文件格式或文件扩展名无效。", "扩展名", "另存"),
            ("PowerPoint 无法打开演示文稿。0x80070005", "权限", "访问权限"),
            ("PowerPoint 找不到文件。", "移动", "U 盘"),
            ("演示文稿被另一个程序使用。", "占用", "同步"),
            ("文件密码不正确。", "密码", "提供者"),
            ("PowerPoint 在尝试打开文件时遇到错误。请检查文档的文件权限，确保有足够的内存。", "不能确定", "正常的课件"),
            ("PowerPoint encountered an error while trying to open the file.", "不能确定", "Office"),
        ]
        for text, cause, action in cases:
            with self.subTest(text=text):
                error = _classify(9, 17, "Microsoft PowerPoint", [text])
                self.assertTrue(error.open_failure)
                self.assertFalse(error.media)
                self.assertEqual(error.text, text)
                self.assertIn(cause, error.cause)
                self.assertIn(action, error.action)
        self.assertIsNone(_classify(9, 17, "Microsoft PowerPoint", ["请输入打开此文件的密码。"]))
        self.assertFalse(_classify(9, 17, "Microsoft PowerPoint", ["无法保存文件。拒绝访问。"]).open_failure)

    def test_custom_dialog_reads_only_once_until_it_disappears(self):
        reader = OfficeLabels()
        visible = [(10, 11, "Microsoft PowerPoint", []), (12, 16, "另存为", [])]
        with patch("evetech.powerpoint_errors._native_dialogs", side_effect=[visible, visible, (), visible]), \
             patch("evetech.powerpoint_errors._uia_text", return_value=["无法读取此演示文稿。"]) as uia:
            first = read_powerpoint_errors(reader)
            self.assertTrue(first[0].open_failure)
            self.assertEqual(read_powerpoint_errors(reader), first)
            uia.assert_called_once_with(10, 11)
            self.assertEqual(read_powerpoint_errors(reader), ())
            self.assertEqual(read_powerpoint_errors(reader), first)
            self.assertEqual(uia.call_count, 2)

    def test_inaccessible_native_windows_have_no_evidence(self):
        with patch("evetech.powerpoint_errors._native_dialogs", side_effect=OSError(5, "Access denied")):
            self.assertEqual(read_powerpoint_errors(), ())

    def test_native_scan_only_reads_visible_labels_in_powerpoint_processes(self):
        labels_read = []
        # HWND 10 is the slide show, 20 its process's modal dialog, 30 a
        # second PowerPoint process and 40 another application altogether.
        windows = {
            10: (1, "screenClass", True),
            20: (1, "#32770", True),
            21: (1, "Static", True),
            22: (1, "Edit", True),
            23: (1, "Static", False),
            24: (3, "Static", True),
            30: (2, "#32770", True),
            40: (3, "#32770", True),
        }
        message = "无法播放视频。"

        class FakeUser32:
            def EnumWindows(self, callback, data):
                for handle in (20, 30, 40):
                    if not callback(handle, data):
                        break

            def EnumChildWindows(self, handle, callback, data):
                if handle == 20:
                    for child in (21, 22, 23, 24):
                        if not callback(child, data):
                            break

            def IsWindowVisible(self, handle):
                return windows[handle][2]

            def GetClassNameW(self, handle, text, _size):
                text.value = windows[handle][1]

            def GetWindowTextW(self, handle, text, _size):
                text.value = {20: "Microsoft PowerPoint", 30: "Cannot play audio.",
                              40: "Cannot play video."}[handle]

            def GetWindowThreadProcessId(self, handle, pid):
                pid._obj.value = windows[handle][0]

            def SendMessageTimeoutW(self, handle, command, size, address, _flags, timeout, copied):
                labels_read.append((handle, command, timeout))
                (ctypes.c_wchar * size).from_address(address).value = message
                copied._obj.value = len(message)
                return 1

        with patch("evetech.powerpoint_errors.sys.platform", "win32"), \
                patch("evetech.powerpoint_errors._WINDOW_CALLBACK", lambda callback: callback), \
                patch("evetech.powerpoint_errors._user32", return_value=FakeUser32()), \
                patch("evetech.powerpoint_errors.monotonic", return_value=1.0), \
                patch("evetech.powerpoint_errors._process_basename", side_effect={
                    1: "POWERPNT.EXE", 2: "POWERPNT.EXE", 3: "EXPLORER.EXE",
                }.__getitem__):
            self.assertEqual([(e.hwnd, e.pid, e.text) for e in read_powerpoint_errors()],
                             [(20, 1, message), (30, 2, "Cannot play audio.")])
        self.assertEqual(len(labels_read), 1)
        handle, command, timeout = labels_read[0]
        self.assertEqual((handle, command), (21, 0x000D))
        self.assertGreater(timeout, 0)
        self.assertLessEqual(timeout, 15)
