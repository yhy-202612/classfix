import unittest
from pathlib import Path

from evetech.ui.preferences import SECTIONS
from evetech.ui.window import DEFAULT_RAIL_MODULES, MODULES


class SettingsLayoutTest(unittest.TestCase):
    def test_native_and_web_tab_lists_match(self):
        expected = ['appearance', 'monitor', 'ai', 'updates']
        self.assertEqual([key for key, _ in SECTIONS], expected)
        examples = Path(__file__).resolve().parents[1] / 'examples'
        source = (examples / 'controls.tsx').read_text(encoding='utf-8')
        tabs = source.split('const sections = [', 1)[1].split('const keys', 1)[0]
        import re
        self.assertEqual(re.findall(r"value: '([a-z]+)'", tabs), expected)
        for key in expected:
            self.assertIn("case '" + key + "':", source)
        for key in ('goose', 'wallpaper'):
            self.assertIn(key, {item[0] for item in MODULES})
            self.assertNotIn(key, DEFAULT_RAIL_MODULES)
        # 桌鹅和壁纸管理不再走设置内的专用面板，而由网页层投影各自页面。
        self.assertNotIn('moduleContent', source)
        workbench = (examples / 'workbench.tsx').read_text(encoding='utf-8')
        self.assertIn('page && <PageBody', workbench)
        bundle = (examples / 'controls.html').read_text(encoding='utf-8')
        self.assertIn('外观与数据', bundle)
        self.assertIn('version-info', bundle)
        for text in ('添加模型提供商', 'API 密钥', '模型目录', '推理等级', '使用已保存的 API key',
                     '清除已保存的 API 密钥', '编辑文字时弹出触控键盘', '系统内存持续偏高时提醒'):
            self.assertIn(text, bundle)
