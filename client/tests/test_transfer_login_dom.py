"""Optional Chromium check. All requests are fulfilled locally, without WeChat login."""
import shutil
import unittest

from evetech.transfer import LOGIN_CHECK, SITE

try:
    from playwright.sync_api import sync_playwright
except ImportError:
    sync_playwright = None


@unittest.skipUnless(sync_playwright and shutil.which("chromium"), "requires Playwright and Chromium")
class LoginCardTest(unittest.TestCase):
    def test_visible_card_only(self):
        with sync_playwright() as pw:
            browser = pw.chromium.launch(executable_path=shutil.which("chromium"))
            try:
                page = browser.new_page()
                page.route("**/*", lambda route: route.fulfill(
                    content_type="text/html", body="<!doctype html><meta charset=utf-8>"))
                page.goto(SITE)
                page.set_content("""
                    <style>section { position:absolute; top:52%; left:50%; width:294px; height:356px;
                       transform:translate(-50%,-50%); display:flex; flex-direction:column; }</style>
                    <section></section>""")
                for width, height in [(910, 606), (680, 415), (1560, 860)]:
                    page.set_viewport_size(dict(width=width, height=height))
                    for html, want in [
                        ("<p>正在打开..</p><button>取消</button>", 1),
                        ("<p>正在打开<span>...</span></p><button>取消</button>", 1),
                        ("<p>正在加载…</p><button>取消</button>", 1),
                        ("<p>正在打开…</p><button>取消</button><textarea></textarea>", 2),
                        ("<p>正在打开…</p><button>取消</button><div contenteditable></div>", 2),
                        ("<p>请在手机上确认</p><button>取消</button>", 0),
                        ("<p>正在打开文件</p><button>取消</button>", 0),
                        ("<p>二维码已过期</p><button>刷新</button>", 0),
                    ]:
                        with self.subTest(width=width, html=html):
                            page.evaluate("html => {document.querySelector('section').innerHTML = html}", html)
                            self.assertEqual(page.evaluate(LOGIN_CHECK), want)
            finally:
                browser.close()

    def test_regional_transition_after_in_place_scan(self):
        from types import SimpleNamespace
        from unittest.mock import Mock

        from evetech.transfer import TransferSession

        regional = "https://szfilehelper.weixin.qq.com/"
        session = TransferSession(510, Mock())
        session.sdk = Mock()
        with sync_playwright() as pw:
            browser = pw.chromium.launch(executable_path=shutil.which("chromium"))
            try:
                page = browser.new_page()
                navigation = []

                def respond(route):
                    url = route.request.url
                    args = SimpleNamespace(uri=url, NavigationId=len(navigation) + 1)
                    session._starting(None, args)
                    if args.Cancel:
                        route.abort()
                        return
                    navigation.append(url)
                    card = ('<section style="position:fixed;inset:30%"><p>正在打开…</p>'
                            '<button>取消</button></section>')
                    route.fulfill(content_type="text/html", body='<meta charset=utf-8>' +
                                  (card if url == SITE else '<textarea></textarea>'))

                page.route("**/*", respond)
                page.goto(SITE)
                self.assertEqual(page.evaluate(LOGIN_CHECK), 1)
                with page.expect_navigation(timeout=3000):
                    page.evaluate("url => {location.replace(url)}", regional)
                self.assertEqual(navigation, [SITE, regional])
                completed = Mock(IsSuccess=True, NavigationId=2)
                completed.QueryInterface.return_value.HttpStatusCode = 200
                session._completed(SimpleNamespace(Source=page.url), completed)
                session.report.assert_called_with(session, "ready")
                self.assertEqual(page.evaluate(LOGIN_CHECK), 2)
            finally:
                browser.close()
