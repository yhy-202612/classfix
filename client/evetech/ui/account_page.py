"""账号与积分独立分页：登录、积分，以及可缩放的「积分用途」信息卡。"""

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import QLineEdit, QVBoxLayout, QWidget

from .. import cloud
from ..points_usage import POINT_USAGE
from .account import masked_phone, valid_phone
from .jobs import run_job
from .widgets import button, horizontal, label, panel
from .window import Page


class AccountPage(Page):
    def __init__(self, settings, save_values, account, on_changed=None, navigate=None,
                 run_analysis=None, availability=None):
        super().__init__("账号与积分", "登录后按次使用云端 AI 诊断；也可以自备 API 密钥，不消耗积分。")
        self.values = settings
        self.save_values = save_values
        self.account = account
        self.on_changed = on_changed or (lambda: None)
        self.navigate = navigate or (lambda _route: None)
        self.run_analysis = run_analysis or (lambda _kind: False)
        self.availability = availability or (lambda _kind: (True, ""))
        self.usage_collapsed = settings.get("points_usage_collapsed") == "1"
        self.cost_labels = {}

        state, content = panel()
        content.addWidget(label("账号", "heading"))
        self.summary = label("", "strong")
        content.addWidget(self.summary)
        self.sign_in = QWidget()
        form = QVBoxLayout(self.sign_in)
        form.setContentsMargins(0, 6, 0, 0)
        form.setSpacing(8)
        row = horizontal(8)
        self.phone = QLineEdit()
        self.phone.setPlaceholderText("11 位手机号")
        self.phone.setMaximumWidth(180)
        row.addWidget(self.phone)
        self.code_button = button("发送验证码", self.send_code)
        row.addWidget(self.code_button)
        self.code = QLineEdit()
        self.code.setPlaceholderText("验证码")
        self.code.setMaximumWidth(120)
        row.addWidget(self.code)
        row.addWidget(button("登录", self.do_login, "primary"))
        row.addStretch()
        form.addLayout(row)
        content.addWidget(self.sign_in)
        self.signed_in_actions = QWidget()
        actions = horizontal(8)
        actions.addWidget(button("刷新积分", self.refresh_points))
        actions.addWidget(button("退出登录", self.sign_out))
        actions.addStretch()
        self.signed_in_actions.setLayout(actions)
        content.addWidget(self.signed_in_actions)
        self.message = label("", "muted")
        content.addWidget(self.message)
        self.body.addWidget(state)

        usage, content = panel()
        heading = horizontal(8)
        heading.addWidget(label("积分用途", "heading"), 1)
        self.usage_toggle = button("", self.toggle_usage, "link")
        self.usage_toggle.setAccessibleName("收起或展开积分用途")
        heading.addWidget(self.usage_toggle)
        content.addLayout(heading)
        content.addWidget(label("登录账号后，下面这些 AI 诊断按次扣除积分；不可用的项目会标注原因。", "muted"))
        self.usage_body = QWidget()
        body = QVBoxLayout(self.usage_body)
        body.setContentsMargins(0, 4, 0, 0)
        body.setSpacing(12)
        self.rows = {}
        for item in POINT_USAGE:
            block = QWidget()
            box = QVBoxLayout(block)
            box.setContentsMargins(0, 4, 0, 4)
            box.setSpacing(4)
            top = horizontal(10)
            top.addWidget(label(item["title"], "strong"), 1)
            cost = label("", "tag", False)
            self.cost_labels[item["kind"]] = cost
            top.addWidget(cost)
            box.addLayout(top)
            box.addWidget(label(item["description"], "small"))
            actions = horizontal(8)
            actions.addWidget(button("前往" + item["route_title"], lambda _checked=False, route=item["route"]:
                                     self.navigate(route), "link", "arrow"))
            run = button("直接分析", lambda _checked=False, kind=item["kind"]: self.run_direct(kind))
            actions.addWidget(run)
            note = label("", "small")
            actions.addWidget(note, 1)
            box.addLayout(actions)
            body.addWidget(block)
            self.rows[item["kind"]] = (run, note)
        content.addWidget(self.usage_body)
        self.body.addWidget(usage)

        self.cooldown = QTimer(self)
        self.cooldown.setInterval(1000)
        self.cooldown.timeout.connect(self.tick_cooldown)
        self.cooldown_left = 0
        self.apply_usage_visibility()
        self.paint()

    # ------------------------------------------------------------------ 缩放
    def toggle_usage(self):
        self.usage_collapsed = not self.usage_collapsed
        value = "1" if self.usage_collapsed else "0"
        if self.save_values({"points_usage_collapsed": value}):
            self.values["points_usage_collapsed"] = value
        self.apply_usage_visibility()

    def apply_usage_visibility(self):
        self.usage_body.setVisible(not self.usage_collapsed)
        self.usage_toggle.setText("展开" if self.usage_collapsed else "收起")

    # ------------------------------------------------------------------ 状态
    def paint(self):
        account = self.account
        if account.signed_in:
            text = "已登录 %s · 剩余 %d 积分" % (masked_phone(account.phone), account.points)
            if account.daily_grant:
                text += " · 每日赠送 %d 分" % account.daily_grant
            if account.phone:
                self.phone.setText(account.phone)
        else:
            text = "当前未登录 · 云端 AI 诊断不可用（仍可用自己的 API 密钥）"
        self.summary.setText(text)
        self.sign_in.setVisible(not account.signed_in)
        self.signed_in_actions.setVisible(account.signed_in)
        for item in POINT_USAGE:
            kind = item["kind"]
            cost = self.cost_labels[kind]
            cost.setText("%d 积分/次" % cloud.cost_of(account, kind))
            run, note = self.rows[kind]
            if not account.signed_in:
                run.setEnabled(False)
                note.setText("登录后可用")
                continue
            available, reason = self.availability(kind)
            run.setEnabled(bool(available))
            note.setText("" if available else (reason or item["hint"]))

    def refresh_on_open(self):
        self.paint()

    # ------------------------------------------------------------------ 动作
    def run_direct(self, kind):
        if not self.account.signed_in:
            self.message.setText("请先登录账号，或到对应页面使用自己的 API 密钥。")
            return
        available, reason = self.availability(kind)
        if not available:
            self.message.setText(reason or "这项分析当前不可用。")
            return
        self.message.setText("正在打开 AI 分析…")
        if self.run_analysis(kind):
            self.paint()
        else:
            self.message.setText("无法启动分析，请先在对应页面完成一次检测。")

    def tick_cooldown(self):
        self.cooldown_left -= 1
        if self.cooldown_left <= 0:
            self.cooldown.stop()
            self.code_button.setEnabled(True)
            self.code_button.setText("发送验证码")
        else:
            self.code_button.setText("%d 秒后可重发" % self.cooldown_left)

    def send_code(self):
        phone = self.phone.text().strip()
        if not valid_phone(phone):
            self.message.setText("请输入 11 位手机号。")
            return
        self.message.setText("正在发送验证码…")
        self.code_button.setEnabled(False)

        def done(result):
            if not isinstance(result, dict) or "error" in result:
                self.code_button.setEnabled(True)
                self.code_button.setText("发送验证码")
                reason = result.get("error") if isinstance(result, dict) else "未知原因"
                self.message.setText("发送失败（%s）。请检查网络后重试。" % reason)
                return
            self.message.setText("验证码已发送至 %s，5 分钟内有效。" % result.get("masked", phone))
            self.cooldown_left = int(result.get("retryAfter") or 60)
            self.code_button.setText("%d 秒后可重发" % self.cooldown_left)
            self.cooldown.start()

        run_job(lambda: _guard(lambda: cloud.request_code(self.account, phone)), done,
                lambda name: (self.code_button.setEnabled(True), self.code_button.setText("发送验证码"),
                              self.message.setText("发送失败（%s）。请检查网络后重试。" % name)))

    def do_login(self):
        phone = self.phone.text().strip()
        code = self.code.text().strip()
        if not valid_phone(phone):
            self.message.setText("请输入 11 位手机号。")
            return
        if not code:
            self.message.setText("请输入收到的验证码。")
            return
        self.message.setText("正在登录…")
        account = self.account

        def operation():
            try:
                result = cloud.login(account, phone, code)
            except cloud.CloudError as error:
                return {"error": str(error)}
            cloud.profile(account)
            return result

        def done(result):
            if isinstance(result, dict) and "error" in result:
                self.message.setText(result["error"])
                return
            self.paint()
            self.on_changed()
            self.message.setText(("已创建账号，赠送 %d 积分。" % account.points)
                                 if result.get("created") else "登录成功，剩余 %d 积分。" % account.points)

        run_job(operation, done, lambda name: self.message.setText("登录失败（%s）。" % name))

    def refresh_points(self):
        if not self.account.signed_in:
            self.message.setText("请先登录。")
            return
        self.message.setText("正在刷新积分…")

        def done(result):
            if isinstance(result, dict) and "error" in result:
                self.message.setText(result["error"])
                return
            self.paint()
            self.on_changed()
            self.message.setText("当前 %d 积分。" % self.account.points)

        run_job(lambda: _guard(lambda: cloud.profile(self.account)), done,
                lambda name: self.message.setText("刷新失败（%s）。" % name))

    def sign_out(self):
        self.account.token = ""
        self.account.points = 0
        self.paint()
        self.on_changed()
        self.message.setText("已退出登录，云端诊断不再可用（仍可用自己的 API 密钥）。")


def _guard(operation):
    """把云端异常折叠成 {error: 中文原因}，避免线程里只剩异常类名。"""
    try:
        return operation()
    except cloud.CloudError as error:
        return {"error": str(error)}
