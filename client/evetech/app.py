import sqlite3
import sys
import json
from datetime import datetime
from pathlib import Path

from PySide6.QtCore import QEventLoop, Qt, QTimer
from PySide6.QtWidgets import QApplication, QMessageBox, QProgressDialog, QSystemTrayIcon

from . import VERSION
from . import cloud
from .wallpaper import launch_bing
from .ai import AIConfig, AIError, validate_config
from .audio import inspect_audio
from .desktop_goose import DesktopGoose, original_goose_available
from .goose_install import use_portable_goose
from .instance import SingleInstance
from .install_location import (EXE_NAME, install_package, installation_offer, installed_version,
                               replace_installation, start_installed)
from .shortcuts import install_shortcuts
from .layered import LayeredDiagnostics
from .monitor import PowerPointWatcher
from .performance import MemoryPressure
from .preflight import inspect_preflight, probe_presentation_api
from .startup import set_startup, startup_enabled
from .storage import Store, data_directory
from .update import cleanup_scripts, cleanup_staging, fetch_manifest, install_root, is_newer, last_update_failure
from .ui.device import DevicePage, open_settings
from .ui.goose import GoosePage
from .ui.ppt_track import PptTrackPage
from .ui.wallpaper import WallpaperPage
from .ui.file_transfer import FileTransferPage
from .ui.account import AccountBar
from .ui.account_page import AccountPage
from .ui.flash import flash_screens
from .ui.history import HistoryPage
from .ui.modules import ModulesPage
from .ui.repair_center import RepairCenterPage
from .ui.overlay import MediaAlerts, MemoryPopup, VideoOffers, VolumePopup
from .ui.popup_stack import PopupStack
from .ui.preferences import AnalysisDialog, SettingsPage
from .ui.report import set_rule_provider
from .ui.jobs import run_job
from .ui.screenshot import ScreenshotTool, motion_enabled
from .ui.splash import StartupSplash
from .ui.tray import TrayIcon
from .ui.theme import apply_theme
from .ui.video import VideoPage
from .ui.widgets import button
from .ui.window import AidPage, HomePage, MainWindow, parse_rail_modules


def _install_with_progress(source, destination, *, replace, title):
    progress = QProgressDialog("正在复制 EveTech 程序文件…", "", 0, 0)
    progress.setWindowTitle(title)
    progress.setWindowModality(Qt.WindowModality.ApplicationModal)
    progress.setCancelButton(None)
    progress.setWindowFlag(Qt.WindowType.WindowCloseButtonHint, False)
    progress.setMinimumDuration(0)
    progress.show()
    loop = QEventLoop()
    result = []

    def install():
        try:
            installer = replace_installation if replace else install_package
            executable = installer(source, destination)
            return (executable[0] if isinstance(executable, tuple) else executable), ""
        except OSError as error:
            return None, str(error)

    def done(value):
        result.append(value)
        loop.quit()

    run_job(install, done, lambda _name: done((None, "复制程序文件时发生意外错误。")))
    if not result:
        loop.exec()
    progress.close()
    return result[0]


def _ask_existing_install(destination, installed):
    """Ask what to do when the standard program directory is already used."""
    newer = installed is not None and is_newer(VERSION, installed)
    dialog = QMessageBox(QMessageBox.Icon.Information, "EveTech 已有安装目录", "当前程序不在标准程序目录。")
    if installed is None:
        lines = [f"目标目录已有文件，无法确认已安装版本，不会覆盖。", "", str(destination)]
    elif newer:
        lines = [f"已安装版本 {installed}，当前版本 {VERSION} 更新。",
                  "可以重装覆盖；旧程序会保留为同目录备份，诊断数据和设置不变。", "", str(destination)]
    else:
        lines = [f"已安装版本 {installed}，不低于当前版本 {VERSION}，不会降级覆盖。",
                  "可以打开已安装的 EveTech，或继续运行当前副本。", "", str(destination)]
    dialog.setInformativeText("\n".join(lines))
    open_button = dialog.addButton("打开已安装的 EveTech", QMessageBox.ButtonRole.AcceptRole)
    reinstall = dialog.addButton(f"重装为当前版本 {VERSION}",
                                 QMessageBox.ButtonRole.DestructiveRole) if newer else None
    keep = dialog.addButton("继续运行当前副本", QMessageBox.ButtonRole.RejectRole)
    dialog.setDefaultButton(open_button)
    dialog.setEscapeButton(keep)
    dialog.exec()
    clicked = dialog.clickedButton()
    if clicked is open_button:
        return "open"
    if reinstall is not None and clicked is reinstall:
        return "reinstall"
    return "keep"


def offer_standard_install():
    """Return an exit code after an accepted install, or None to continue here."""
    try:
        offer = installation_offer()
    except OSError:
        return None  # The normal startup path reports inaccessible Windows data.
    if offer is None:
        return None
    source, destination = offer
    installed = installed_version(destination) if destination.exists() else None
    if destination.exists() or destination.is_symlink():
        choice = _ask_existing_install(destination, installed)
        if choice == "open":
            try:
                start_installed(destination / EXE_NAME)
            except OSError as error:
                QMessageBox.warning(None, "无法打开已安装的 EveTech",
                                    f"{destination / EXE_NAME}\n\n{error}")
                return None
            return 0
        if choice != "reinstall":
            return None
        if QMessageBox.question(
                None, "重装覆盖已安装的 EveTech？",
                f"将用当前版本 {VERSION} 覆盖已安装版本 {installed}。\n\n"
                "旧程序会保留为同目录备份，设置和诊断记录不受影响。继续吗？",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No) != QMessageBox.StandardButton.Yes:
            return None
        executable, detail = _install_with_progress(source, destination, replace=True,
                                                    title="重装 EveTech")
        if executable is None:
            QMessageBox.warning(None, "重装失败，已恢复原安装",
                                f"{detail}\n\n原来的已安装版本仍然可用。")
            return None
        if getattr(sys, "frozen", False):
            install_shortcuts(executable)
        try:
            start_installed(executable)
        except OSError as error:
            QMessageBox.warning(None, "已重装，但未能启动 EveTech",
                                f"{executable}\n\n{error}\n\n请从资源管理器打开此程序。")
            return 1
        return 0

    answer = QMessageBox.question(
        None, "安装到标准程序目录？",
        f"当前程序不在标准程序目录。是否将完整程序安装到以下位置并启动？\n\n{destination}\n\n"
        "无需管理员权限。原副本、设置和诊断记录不会被删除。选「否」则留在原位置运行。",
        QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No, QMessageBox.StandardButton.No,
    )
    if answer != QMessageBox.StandardButton.Yes:
        return None

    executable, detail = _install_with_progress(source, destination, replace=False, title="安装 EveTech")
    if executable is None:
        QMessageBox.warning(
            None, "未能安装 EveTech",
            f"{detail}\n\n原文件没有改动。若当前目录受限，请在资源管理器中手动复制完整程序目录，"
            f"然后打开其中的 EveTech.exe。\n\n目标：{destination}",
        )
        return 1
    # Only a real installed (frozen) copy registers shortcuts. Unfrozen test
    # runs must never write to the user's Desktop or Start menu.
    shortcut_results = install_shortcuts(executable) if getattr(sys, "frozen", False) else {}
    if shortcut_results and not shortcut_results.get("desktop", False):
        QMessageBox.warning(
            None, "已安装，但桌面快捷方式没有创建",
            "程序已经复制到标准程序目录，可以正常使用。\n\n"
            "桌面快捷方式创建失败，请检查当前用户桌面目录的写入权限；"
            "也可以手动为 EveTech.exe 创建快捷方式。",
        )
    try:
        start_installed(executable)
    except OSError as error:
        QMessageBox.warning(None, "已安装，但未能启动 EveTech", f"{executable}\n\n{error}\n\n请从资源管理器打开此程序。")
        return 1
    return 0


def replace_blocking_instance(instance):
    candidate = instance.replacement_candidate()
    if candidate is None:
        QMessageBox.warning(None, "无法启动 EveTech",
                            "无法确认阻止启动的是哪个进程。请从托盘退出旧版 EveTech 或 ClassFix，再重试。")
        return False
    _pid, _created, exe = candidate
    dialog = QMessageBox(QMessageBox.Icon.Warning, "EveTech 已在运行",
                         "检测到另一个 EveTech 或 ClassFix 正在运行。")
    dialog.setInformativeText(f"{exe}\n\n可关闭该实例并启动当前版本。此操作不会卸载旧版或删除文件，"
                              "但旧实例中尚未保存的操作可能丢失。")
    replace = dialog.addButton("关闭另一实例并启动此版本", QMessageBox.ButtonRole.DestructiveRole)
    cancel = dialog.addButton(QMessageBox.StandardButton.Cancel)
    dialog.setDefaultButton(cancel)
    dialog.setEscapeButton(cancel)
    dialog.exec()
    if dialog.clickedButton() is not replace:
        return False
    if instance.close_blocking_instance(candidate) and instance.listen() == "primary":
        return True
    QMessageBox.warning(None, "未能切换实例", "请从托盘退出旧版，然后重新打开当前版本。")
    return False


def create_window(directory=None, *, offline=False, splash=None):
    app = QApplication.instance()
    window = MainWindow()
    if splash is not None:
        splash.begin(window)
    go = window.navigate
    root = Path(directory) if directory is not None else data_directory()
    settings = {}
    store = None
    try:
        store = Store(root)
        settings = store.settings()
    except (OSError, sqlite3.Error):
        store = None
        window.statusBar().showMessage("本地数据库暂不可用。本次仍可进行检测。")

    if not (install_root() / "examples").is_dir():
        # 轻量版安装会删除 examples/（液态玻璃前端资源）：按经典界面启动，
        # 不创建 WebView2，也不让旧的 ui_material=glass 设置把界面卡在空白页。
        settings["ui_material"] = "classic"

    use_portable_goose(settings)
    if splash is not None:
        splash.advance(.12)

    def records(limit=150, kind=None):
        if store:
            try:
                return store.records(limit, kind)
            except (ValueError, KeyError, sqlite3.Error):
                window.statusBar().showMessage("部分本地记录无法读取。")
        return []

    def save_settings(values):
        if not store:
            return False
        try:
            store.update_settings(values)
        except sqlite3.Error:
            return False
        return True

    def persist(initial, latest, recovery, record_id):
        if store:
            try:
                return store.save(initial, latest, recovery, record_id)
            except (OSError, sqlite3.Error):
                window.statusBar().showMessage("本次记录未能写入本地数据库。")
        return record_id

    def refresh_home():
        checks = records(1, "check")
        previous = records(3)
        if checks:
            report = checks[0].latest
            home.health.setText(f"{report.time[:16].replace('T', ' ')} 的巡检结果\n{report.summary()}")
        if previous:
            home.history.setText("\n".join(f"{item.latest.time[5:16].replace('T', ' ')}  ·  {item.latest.title}"
                                          for item in previous))

    def verify_projection():
        """在副屏上闪示，让老师亲眼确认教学屏真的投出了画面。"""
        count = flash_screens()
        if not count:
            QMessageBox.information(
                window, "没有可闪示的副屏",
                "Windows 当前只检测到一块屏幕，无法在教学屏上闪示验证。\n\n"
                "请先打开投影电源、插好线缆，按 Win+P 选择「复制」，再重新检测。")
            return
        answer = QMessageBox.question(
            window, "投影验证",
            "已在 %d 块副屏上闪示 4 秒蓝色画面，画面写着「EveTech 投影验证」。\n\n"
            "教学屏（投影）上是否出现了这个画面？" % count,
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.Yes)
        if answer == QMessageBox.StandardButton.Yes:
            stamp = datetime.now().isoformat(timespec="seconds")
            window.settings_values["projection_verified"] = stamp
            save_settings({"projection_verified": stamp})
            window.statusBar().showMessage("投影验证已确认 · %s"
                                           % stamp[5:16].replace("T", " "), 12000)
        else:
            window.statusBar().showMessage(
                "教学屏没有出现闪示画面。请核对投影输入源、分配器与 Win+P 模式。", 20000)

    def probe_office():
        """真调一次放映接口，给出「能不能放映」的确定结论。"""
        if QMessageBox.question(
                window, "实测放映接口",
                "这一步会真实调用放映接口（Microsoft PowerPoint 与 WPS 演示都会实测），\n"
                "并真的启动一次放映、约 0.3 秒后自动退出。\n"
                "若放映程序没有在运行，会短暂启动一个后台窗口（随后自动关闭），\n"
                "首次检测通常需要 10~40 秒，请稍候。\n\n继续吗？",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.Yes) != QMessageBox.StandardButton.Yes:
            return

        def ready(result):
            ok, text = result
            window.statusBar().showMessage(text, 20000)
            show = QMessageBox.information if ok else QMessageBox.warning
            show(window, "放映接口实测", text)

        def failed(name):
            window.statusBar().showMessage("实测放映接口失败（%s）。" % name, 15000)

        # 首次实测会拉起放映程序（WPS 冒充时尤其慢，实测 37 秒），必须给出等待提示。
        window.statusBar().showMessage("正在启动放映程序并检测放映接口，最长约 40 秒…", 0)
        run_job(probe_presentation_api, ready, failed)

    account = cloud.Account.from_settings(settings)

    def points_changed(points):
        account.points = points
        page = window.pages.get("account", (None, None))[0]
        if page is not None:
            page.paint()
        bar = getattr(window, "account_bar", None)
        if bar is not None:
            bar.refresh()

    rule_state = {"payload": None}

    def rule_extras(report):
        payload = rule_state.get("payload")
        if not payload:
            return []
        return cloud.extras_for(payload, getattr(report, "kind", "check"),
                                [check.key for check in report.checks])

    set_rule_provider(rule_extras)

    def refresh_rules():
        """24 小时节流拉一次云端规则包；任何失败都静默跳过，不影响离线使用。"""
        cache = cloud.load_cache(root)
        if cloud.cache_fresh(cache):
            rule_state["payload"] = cache.get("payload")
            return
        etag = (cache or {}).get("etag", "")

        def operation():
            try:
                payload, fresh_etag = cloud.rules(account, etag)
            except cloud.CloudError:
                return (cache or {}).get("payload")
            if payload is None:
                cloud.touch_cache(root, cache)
                return (cache or {}).get("payload")
            cloud.save_cache(root, payload, fresh_etag)
            return payload

        run_job(operation, lambda payload: rule_state.update(payload=payload), lambda _name: None)

    def analyze_report(report, recovery):
        """Open the summary preview if there is a configured analysis provider."""
        config = preferences.config()
        try:
            validate_config(config)
            model_ready = True
        except AIError:
            config, model_ready = AIConfig("", ""), False
        if not account.signed_in and not model_ready:
            answer = QMessageBox.question(
                window, "AI 尚未配置",
                "设置好任意一种 AI 服务即可分析。\n\n"
                "· 选择本机 Ollama 和已下载的模型\n"
                "· 登录 EveTech 账号，用积分调用云端诊断（每天赠送 5 积分，诊断每次 1~2 积分）\n"
                "· 填写自己的 API 配置直连，不消耗积分\n\n"
                "现在去「设置」配置吗？",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.Yes)
            if answer == QMessageBox.StandardButton.Yes:
                go("settings").open_section("ai")
            return
        AnalysisDialog(window, config, report, recovery, account=account,
                       on_points=points_changed).exec()
        points_changed(account.points)

    apply_theme(app, glass=settings.get("ui_material") != "classic", scheme=settings.get("theme"))
    watcher = PowerPointWatcher(lambda: settings.get("ffprobe", ""),
                                int(settings.get("low_volume_threshold", "25")), window)
    diagnostics = LayeredDiagnostics(persist, lambda: settings.get("media_etw", "1") != "0", window)
    watcher.monitoring_changed.connect(diagnostics.set_monitoring)
    watcher.playback_failure.connect(diagnostics.handle_playback_failure)
    watcher.media_record.connect(diagnostics.record_media_problem)
    watcher.dialog_error.connect(diagnostics.record_dialog_error)

    def runtime_changed(values):
        if values.get("memory_alerts") == "0":
            popup = getattr(window, "memory_popup", None)
            if popup is not None:
                popup.close()
        if values.get("media_etw") == "0":
            diagnostics.cancel_trace()
        tray = getattr(window, "tray", None)
        if "low_volume_threshold" in values:
            watcher.set_threshold(values["low_volume_threshold"])
        if "monitor_enabled" in values:
            monitor_enabled = values["monitor_enabled"] != "0"
            watcher.set_enabled(monitor_enabled)
            if tray and tray.monitor_action.isChecked() != monitor_enabled:
                tray.monitor_action.blockSignals(True)
                tray.monitor_action.setChecked(monitor_enabled)
                tray.monitor_action.blockSignals(False)
        desktop_goose = getattr(window, "desktop_goose", None)
        if desktop_goose is not None:
            if tray is not None and tray.goose_enabled_action is not None:
                tray.goose_enabled_action.setChecked(desktop_goose.goose_enabled())
            desktop_goose.refresh()

    def account_changed():
        """登录 / 退出后把登录态写回设置，并同步账号分页与右上角账号栏。"""
        values = account.as_settings()
        window.settings_values.update(values)
        save_settings(values)
        page = window.pages.get("account", (None, None))[0]
        if page is not None:
            page.account = account
            page.paint()
        bar = getattr(window, "account_bar", None)
        if bar is not None:
            bar.account = account
            bar.refresh()

    def open_account():
        window.showNormal()
        window.raise_()
        window.activateWindow()
        go("account")

    account_bar = AccountBar(account, open_account)
    window.set_account_bar(account_bar)
    if splash is not None:
        splash.advance(.24)

    preferences = SettingsPage(app, settings, save_settings, root, runtime_changed, open_module=go)
    diagnostics.log_status_changed.connect(preferences.event_log_status.setText)
    if splash is not None:
        splash.advance(.4)

    home = HomePage(go, lambda: go("check").start(), refresh_home)
    window.add_page("home", home)
    window.add_page("video", VideoPage(lambda: settings.get("ffprobe", ""), inspect_audio, persist, analyze_report,
                                         open_setting=lambda key: open_settings(window, key),
                                         settings=settings, save_values=save_settings, store=store))
    window.add_page("audio", DevicePage("声音诊断", "检查 Windows 音频输出、系统音量与 PowerPoint 会话。",
                                         inspect_audio, (("sound", "声音设置"), ("mixer", "音量混合器")),
                                         persist, analyze_report, verification=True, sound_test=True))
    window.add_page("check", DevicePage("课前巡检", "读取本机声音、显示器、网络和常见教学设备的状态。",
                                         inspect_preflight, (("display", "显示设置"), ("network", "网络设置")),
                                         persist, actions=(("验证投影投出", verify_projection),
                                                           ("实测放映接口", probe_office))))
    window.add_page("aid", AidPage(lambda case: go("video").begin(case), lambda: go("audio").start(), lambda: go("check").start()))
    window.add_page("history", HistoryPage(records))
    window.add_page("repairs", RepairCenterPage(store))
    window.add_page("settings", preferences)
    if splash is not None:
        splash.advance(.54)

    def build_track_operations(deck):
        """各模块针对当前放映课件的操作；没有课件时统一标注原因。"""
        exists = bool(deck) and Path(deck).is_file()
        reason = "" if exists else "需要已打开的本地课件"
        playing = bool(getattr(watcher, "slideshow_active", False))

        def open_video_list():
            page = go("video")
            page.set_file("deck_path", deck)
            page.open_video_library(selected_deck=True)

        def start_video_diagnosis():
            page = go("video")
            page.begin("format")
            page.set_file("deck_path", deck)

        def check_audio():
            go("audio").start()

        return (
            {"module": "视频诊断", "title": "检索该课件的视频", "action": "打开视频清单",
             "description": "按页码列出课件中的视频，可直接播放或定位失效引用。",
             "enabled": exists, "reason": reason, "run": open_video_list},
            {"module": "视频诊断", "title": "用该课件开始视频诊断", "action": "开始诊断",
             "description": "把当前课件带入 PPT 视频诊断，检查引用与编码。",
             "enabled": exists, "reason": reason, "run": start_video_diagnosis},
            {"module": "声音诊断", "title": "对照本次放映检查音量", "action": "开始检查",
             "description": "读取系统音量、输出设备和 PowerPoint 音量会话。",
             "enabled": exists and playing, "reason": "需要正在放映的课件" if not playing else reason,
             "run": check_audio},
            {"module": "诊断记录", "title": "查看这堂课留下的记录", "action": "打开记录",
             "description": "查看本机保存的故障证据、处理建议和复测结果。",
             "enabled": True, "reason": "", "run": lambda: go("history")},
        )

    track_page = PptTrackPage(watcher, settings, save_settings, build_track_operations)
    track_page.records = records
    track_page.inspect.clicked.connect(lambda: go("video").inspect_open_failure())
    watcher.processes_changed.connect(track_page.set_processes)
    watcher.dialog_error.connect(track_page.on_error)
    watcher.monitoring_changed.connect(track_page.set_monitoring)
    window.add_page("ppt_track", track_page)
    watcher.presentation_changed.connect(track_page.set_presentation)
    watcher.slideshow_changed.connect(track_page.set_slideshow)
    watcher.status.connect(track_page.set_status)

    def open_ai_settings():
        window.navigate("settings")
        preferences.open_section("ai")

    def open_startup_settings():
        window.navigate("settings")
        preferences.open_section("monitor")

    video_page = window.pages["video"][0]

    def latest_record(kind):
        items = records(1, kind)
        return (items[0].latest, items[0].recovery) if items else (None, "pending")

    def point_analysis_available(kind):
        if kind == "video":
            if not video_page.deck_path:
                return False, "需先在「PPT 视频诊断」指定 PPT 课件"
            if video_page.latest is None:
                return False, "需先在「PPT 视频诊断」完成一次检测"
            return True, ""
        report, _recovery = latest_record(kind)
        if report is None:
            return False, ("先运行一次课前巡检，再回来分析" if kind == "check"
                           else "先运行一次声音诊断，再回来分析")
        return True, ""

    def run_point_analysis(kind):
        if kind == "video":
            report, recovery = video_page.latest, video_page.recovery
        else:
            report, recovery = latest_record(kind)
        if report is None:
            return False
        analyze_report(report, recovery)
        return True

    window.add_page("account", AccountPage(settings, save_settings, account, account_changed, go,
                                           run_point_analysis, point_analysis_available))
    window.add_page("goose", GoosePage(settings, save_settings, runtime_changed, open_ai_settings))
    window.add_page("wallpaper", WallpaperPage(settings, save_settings, open_startup_settings,
                                               defer_load=True))
    window.add_page("transfer", FileTransferPage(settings, save_settings))
    window.add_page("modules", ModulesPage(go, window.rail_quick_modules, window.set_rail_modules, save_settings))
    window.set_rail_modules(parse_rail_modules(settings.get("rail_modules", "")))
    window.navigate("settings")
    window.watcher = watcher
    if splash is not None:
        splash.advance(.68)
    window.layered_diagnostics = diagnostics
    window.settings_values = settings
    window.save_settings = save_settings
    if not offline:
        refresh_rules()
    return window


def wire_monitor_popups(watcher, media_alerts, volume_popup):
    watcher.media_problem.connect(media_alerts.notify_problem)
    watcher.low_volume.connect(volume_popup.notify)
    volume_popup.dismissed.connect(watcher.suppress_current_playback)


def wire_desktop_goose_tray(window, goose_page, desktop_goose, open_goose_settings):
    tray = window.tray
    action = tray.goose_enabled_action

    def set_enabled(enabled):
        if enabled and not original_goose_available(window.settings_values.get("desktop_goose_folder", "")):
            action.setChecked(desktop_goose.goose_enabled())
            open_goose_settings()
            goose_page.goose_status.setText("请选择解压后的 Desktop Goose v0.31 文件夹，再点「保存设置」。")
            return
        value = "1" if enabled else "0"
        if not window.save_settings({"desktop_goose_enabled": value}):
            action.setChecked(desktop_goose.goose_enabled())
            tray.showMessage("桌鹅", "未能保存桌鹅设置。",
                             QSystemTrayIcon.MessageIcon.Warning)
            return
        window.settings_values["desktop_goose_enabled"] = value
        goose_page.goose_enabled.setChecked(enabled)
        goose_page.goose_status.setText("桌鹅已启用。" if enabled else "桌鹅已关闭。")
        desktop_goose.refresh()

    action.setChecked(desktop_goose.goose_enabled())
    action.triggered.connect(set_enabled)


def main():
    QApplication.setAttribute(Qt.ApplicationAttribute.AA_ShareOpenGLContexts)
    app = QApplication(sys.argv)
    app.setApplicationName("EveTech")
    app.setOrganizationName("EveTech")
    app.setQuitOnLastWindowClosed(False)

    quick_smoke = sys.argv[1:2] == ["--quick-smoke-test"]
    smoke_mode = quick_smoke or sys.argv[1:2] == ["--smoke-test"]
    if not smoke_mode:
        install_exit = offer_standard_install()
        if install_exit is not None:
            return install_exit
        try:
            cleanup_staging()
            cleanup_scripts()
        except OSError:
            pass
    instance = None
    if not smoke_mode:
        pending = {}

        def receive(message):
            window = pending.get("window")
            if window and message == "show":
                window.showNormal()
                window.raise_()
                window.activateWindow()

        # Share the guard with existing ClassFix versions that use the same database.
        lock_path = data_directory() / "instance.lock"
        try:
            instance = SingleInstance("ClassFix-PowerPoint-Monitor", lock_path, receive, app)
            state = instance.listen()
        except OSError as error:
            QMessageBox.critical(None, "无法访问 EveTech 数据目录", f"{lock_path.parent}\n\n{error}")
            return 1
        if state == "handoff":
            return 0
        if state == "error":
            stage, detail = instance.startup_error
            if stage == "lock":
                reason = "当前进程没有权限创建实例锁。" if detail == "PermissionError" else "无法创建实例锁。"
                message = f"{reason}\n\n{lock_path}\n\n系统状态：{detail}"
            else:
                message = f"无法建立本地实例通信。\n\n{detail}"
            QMessageBox.critical(None, "无法启动 EveTech", message)
            return 1
        if state == "blocked" and not replace_blocking_instance(instance):
            return 0

    background = "--background" in sys.argv
    splash = StartupSplash() if not (smoke_mode or background) and motion_enabled() else None
    window = create_window(offline=smoke_mode, splash=splash)
    if instance:
        pending["window"] = window

    if smoke_mode:
        window.show()
        def smoke_test():
            try:
                if len(sys.argv) != 3:
                    app.exit(2)
                    return
                if quick_smoke:
                    page = window.pages["settings"][0]
                    for key in ("appearance", "monitor", "ai", "updates"):
                        page.open_section(key)
                        if page.active_section != key or not page.buttons[key].isChecked():
                            raise RuntimeError("settings section selection mismatch")
                    output = {"version": VERSION, "window": window.isVisible(), "sections": list(page.buttons)}
                    if sys.platform == "win32" and getattr(sys, "frozen", False):
                        from .transfer import load_sdk
                        sdk, _ = load_sdk()
                        output["transfer_sdk"] = bool(sdk.ICoreWebView2Environment10)
                else:
                    output = inspect_preflight().to_dict()
                Path(sys.argv[2]).write_text(json.dumps(output, ensure_ascii=False), encoding="utf-8")
            except Exception:
                import traceback
                Path(sys.argv[2]).write_text(traceback.format_exc(), encoding="utf-8")
                app.exit(1)
            else:
                app.quit()

        QTimer.singleShot(200, smoke_test)
        return app.exec()

    stack = PopupStack(app)
    media_alerts = MediaAlerts(app, stack, window.settings_values)

    def inspect_open_failure():
        window.showNormal()
        window.raise_()
        window.activateWindow()
        window.navigate("video").inspect_open_failure()

    media_alerts.check_requested.connect(inspect_open_failure)
    volume_popup = VolumePopup(app, stack)
    video_offers = VideoOffers(app, stack)
    window.watcher.video_available.connect(video_offers.offer)
    memory_popup = MemoryPopup(app, stack, window.settings_values.get("memory_snoozed_until"),
                               lambda until: window.save_settings({"memory_snoozed_until": str(until)}))
    window.memory_popup = memory_popup
    memory = MemoryPressure(lambda: window.settings_values.get("memory_alerts", "1") != "0", window)
    memory.sampled.connect(memory_popup.update_if_open)
    memory.high.connect(lambda percent, available: memory_popup.notify(percent, available, window.watcher.show_location))
    memory.timer.start()
    wire_monitor_popups(window.watcher, media_alerts, volume_popup)
    preferences = window.pages["settings"][0]
    goose_page = window.pages["goose"][0]
    wallpaper_page = window.pages["wallpaper"][0]
    desktop_goose = DesktopGoose(window.settings_values, preferences.config, window)
    window.desktop_goose = desktop_goose
    desktop_goose.status.connect(goose_page.goose_status.setText)
    desktop_goose.wander_status.connect(goose_page.wander_status.setText)
    goose_page.goose_preview.clicked.connect(lambda: desktop_goose.preview(window.winId()))
    window.watcher.slideshow_changed.connect(desktop_goose.set_slideshow)
    app.aboutToQuit.connect(desktop_goose.shutdown)
    app.aboutToQuit.connect(window.watcher.shutdown)

    def open_goose_settings():
        window.showNormal()
        window.raise_()
        window.activateWindow()
        window.navigate("goose")

    def open_screenshot_ai_settings():
        window.showNormal()
        window.raise_()
        window.activateWindow()
        window.navigate("settings")
        preferences.open_section("ai")

    screenshot = ScreenshotTool(
        preferences.config, open_screenshot_ai_settings,
        lambda message: QMessageBox.warning(window, "截图问 AI", message),
    )
    desktop_goose.shots.tool = screenshot
    window.capture_button = button("截图问 AI", screenshot.start)
    window.bar_extra.insertWidget(0, window.capture_button)
    window.sync_workspace()

    def quit_application():
        window.allow_exit = True
        window.watcher.shutdown()
        if window.tray is not None:
            window.tray.hide()
        app.quit()

    # 设置页的「立即重启并更新」也要走这里：只调 QApplication.quit() 时
    # 监视器还在轮询 PowerPoint、托盘图标还在，替换脚本等不到进程退出就会中止。
    window.quit_application = quit_application

    if QSystemTrayIcon.isSystemTrayAvailable():
        window.tray = TrayIcon(window, window.watcher, quit_application, desktop_goose, open_goose_settings,
                               screenshot.start)
        wire_desktop_goose_tray(window, goose_page, desktop_goose, open_goose_settings)
        window.background_enabled = True
        window.tray.monitor_action.setChecked(window.settings_values.get("monitor_enabled", "1") != "0")

        def persist_tray_monitor(enabled):
            value = "1" if enabled else "0"
            window.settings_values["monitor_enabled"] = value
            window.save_settings({"monitor_enabled": value})
            # 托盘改了要立刻生效，不能等下次启动（设置页走的是 runtime_changed，这里得自己调）
            window.watcher.set_enabled(enabled)
            # 设置页的开关跟着托盘走。原来是直接引用 create_window 的局部变量 preferences，
            # 在 main() 里根本取不到（NameError），只能通过 window.pages 拿页面对象。
            page = window.pages.get("settings", (None, None))[0]
            if page is not None and hasattr(page, "monitor"):
                page.monitor.blockSignals(True)
                page.monitor.setChecked(enabled)
                page.monitor.blockSignals(False)
                page.sync_controls()

        window.tray.monitor_action.toggled.connect(persist_tray_monitor)
        window.tray.show()
    else:
        window.tray = None
        window.background_enabled = False
        app.setQuitOnLastWindowClosed(True)

    if not background:
        window.show()
    elif window.settings_values.get("wallpaper_bing_at_login") == "1":
        def start_bing():
            if window.settings_values.get("wallpaper_bing_at_login") == "1":
                run_job(launch_bing, wallpaper_page.wallpaper_status.setText,
                        lambda _name: wallpaper_page.wallpaper_status.setText("登录时未能启动 Bing 壁纸。"))

        QTimer.singleShot(7500, start_bing)
    if window.settings_values.get("monitor_enabled", "1") != "0":
        window.watcher.start()
    if desktop_goose.active():
        desktop_goose.refresh()

    def configure_startup():
        if not getattr(sys, "frozen", False) or window.settings_values.get("startup_prompted") == "1":
            return
        answer = QMessageBox.question(
            window, "让 EveTech 随 Windows 启动？",
            "EveTech 需要常驻后台监视 PowerPoint。是否为当前用户启用开机自启？\n\n"
            "之后可以在“设置”中随时关闭。",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.Yes)
        if answer == QMessageBox.StandardButton.Yes:
            # 自启要先起一次 PowerShell 写快捷方式，慢机器上可能十几秒才回来。
            # 成功与否必须说出来：静默失败会让用户以为设好了，下次开机却发现没有。
            QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
            try:
                created = set_startup(True)
            finally:
                QApplication.restoreOverrideCursor()
            if not created:
                QMessageBox.information(
                    window, "开机自启没有设置成功",
                    "创建自启快捷方式失败了（这台机器启动 PowerShell 较慢，或安全软件拦住了）。\n\n"
                    "可以稍后在“设置 → 常规”里再点一次「随 Windows 启动」；"
                    "仍然不行的话，手动把 EveTech.exe 的快捷方式放进"
                    "「开始菜单 → 启动」文件夹即可，效果一样。")
        window.save_settings({"startup_prompted": "1"})
        window.settings_values["startup_prompted"] = "1"

    def silent_update_check():
        if window.settings_values.get("update_check", "1") == "0":
            return
        last = window.settings_values.get("update_last_check", "")
        try:
            checked = datetime.fromisoformat(last)
        except ValueError:
            checked = None
        if checked is not None and (datetime.now() - checked).total_seconds() < 86400:
            return

        def remember():
            stamp = datetime.now().isoformat(timespec="seconds")
            window.settings_values["update_last_check"] = stamp
            window.save_settings({"update_last_check": stamp})

        def ready(manifest):
            remember()
            if not isinstance(manifest, dict) or not manifest.get("available"):
                return
            text = "EveTech %s 已发布（当前 %s），可在“设置 → 软件更新”安装。" % (manifest["version"], VERSION)
            if window.tray is not None:
                window.tray.showMessage("EveTech 有更新", text, QSystemTrayIcon.MessageIcon.Information, 8000)
            window.statusBar().showMessage(text, 20000)

        run_job(fetch_manifest, ready, lambda _name: remember())

    def report_update_problem():
        """上次更新失败过就说清楚，别让用户对着「装了但打不开」发呆。"""
        message = last_update_failure()
        if not message:
            return
        window.statusBar().showMessage(message, 30000)
        if window.tray is not None:
            window.tray.showMessage("EveTech 上次更新未完成", message,
                                    QSystemTrayIcon.MessageIcon.Warning, 15000)

    def after_startup():
        if not window.isVisible():
            return
        if not wallpaper_page.loaded:
            QTimer.singleShot(500, wallpaper_page.refresh_on_open)
        QTimer.singleShot(500, configure_startup)

    if splash is not None:
        splash.finished.connect(after_startup)
        splash.ready()
    elif not background:
        after_startup()
    QTimer.singleShot(4000, silent_update_check)
    QTimer.singleShot(6000, report_update_problem)
    return app.exec()
