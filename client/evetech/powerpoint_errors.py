"""Read failure text exposed by native PowerPoint dialogs.

Inline messages and custom controls may not expose their text here. A dialog
is attributed to a PowerPoint process, not to a particular presentation or page.
"""

import ctypes
import re
import sys
from ctypes import wintypes
from dataclasses import dataclass
from functools import lru_cache
from time import monotonic

from .opencheck import POWERPOINT_IMAGE, _process_basename

_DIALOG_CLASSES = {"#32770", "netuihwnd", "nuidialog"}
_MEDIA_WORD = re.compile(
    r"视频|視訊|影片|音频|音訊|媒[体體]|影音|编解码|編解碼|解[码碼]器|"
    r"\b(?:audio|video|media|codec|decoder)s?\b", re.IGNORECASE
)
_FAILURE_WORD = re.compile(
    r"无法|無法|不能|未能|找不到|缺少|缺失|丢失|遺失|不支持|不支援|"
    r"不受支持|不受支援|失[败敗]|[损損][坏壞]|錯誤|错误|不兼容|不相容|"
    r"\b(?:cannot|can['’]t|could not|couldn['’]t|unable|failed|failure|error|"
    r"unsupported|missing|corrupt(?:ed)?|not (?:supported|found|available|installed)|"
    r"does not support|incompatible)\b", re.IGNORECASE
)

# Specific messages take precedence over a generic error. Match the wording
# of the dialog so an ordinary Save As or print prompt is not a failure.
_ERROR_FAMILIES = tuple((re.compile(pattern, re.IGNORECASE), title, action) for pattern, title, action in (
    (r"发现.{0,25}[内內]容.{0,14}(?:有问题|有問題|损坏|損壞)|尝试修复|嘗試修復|"
     r"文件.{0,8}(?:损坏|損壞)|found a problem with content|try to repair|(?:file|presentation) (?:is |may be )corrupt",
     "PowerPoint 课件损坏或请求修复",
     "保留原件。在 PowerPoint 用「打开并修复」处理副本，成功后另存为新文件。"),
    (r"(?:密码|密碼).{0,12}(?:不正确|不正確|错误|錯誤|不匹配)|(?:incorrect|invalid|wrong) password|"
     r"password (?:is incorrect|does not match)|(?:无法|無法|不能|cannot) (?:decrypt|解密)",
     "PowerPoint 密码或加密错误", "核对课件密码，或请课件提供者发送可访问的副本。"),
    (r"(?:无法|無法|不能|未能).{0,20}(?:受保护的视图|受保護的檢視)|"
     r"(?:could not|cannot|unable to|can't).{0,36}protected view|(?:macro|宏|巨集).{0,30}(?:被阻止|已封鎖|blocked)",
     "PowerPoint 安全策略阻止操作", "核对课件来源和学校的 Office 策略。需要访问时请联系管理员。"),
    (r"磁盘空间不足|磁碟空間不足|磁盘已满|磁碟已滿|内存不足|記憶體不足|"
     r"disk (?:is full|space is low)|not enough (?:disk space|memory)|out of (?:disk space|memory)",
     "PowerPoint 存储或内存不足", "先确认磁盘剩余空间和内存，再重试原操作。"),
    (r"拒绝访问|拒絕存取|没有.{0,8}权限|沒有.{0,8}權限|被另一个.{0,14}(?:打开|使用)|"
     r"文件.{0,10}(?:被占用|被鎖定)|access (?:is )?denied|permission denied|"
     r"you (?:do not|don't) have permission|(?:file|presentation) is (?:locked|in use)",
     "PowerPoint 文件权限或占用错误", "检查课件是否被其他程序占用。可尝试复制到本地有权限的文件夹。"),
    (r"找不到.{0,10}(?:文件|檔案|路径|路徑)|(?:文件|檔案|路径|路徑).{0,10}不存在|"
     r"(?:cannot|could not|can't) find (?:the )?(?:file|path)|(?:file|path) (?:was )?not found",
     "PowerPoint 找不到文件或路径", "检查文件是否移动，以及 U 盘或网络位置是否仍可访问。"),
    (r"(?:无法|無法|不能|未能).{0,12}(?:保存|儲存|另存|导出|匯出|发布|發佈)|"
     r"(?:保存|儲存|导出|匯出|发布|發佈)(?:时|時)?(?:失败|失敗|出错|出錯)|"
     r"(?:cannot|could not|can't|unable to|failed to) (?:save|export|publish)|"
     r"(?:error|problem) (?:while|when) (?:saving|exporting|publishing)",
     "PowerPoint 保存或导出错误", "先保留打开的课件，尝试另存为本地的新文件，再核对空间和目录权限。"),
    (r"(?:无法|無法|不能|未能).{0,12}(?:打印|列印)|(?:打印|列印)(?:失败|失敗|出错|出錯)|"
     r"(?:cannot|could not|can't|unable to|failed to) print|(?:printer|printing) error",
     "PowerPoint 打印错误", "确认打印机在线且有权限，也可先导出 PDF 核对版式。"),
    (r"(?:无法|無法|不能|未能).{0,14}(?:加载|載入).{0,12}(?:加载项|增益集|宏|巨集)|"
     r"(?:addin|add[- ]in|macro).{0,30}(?:failed|could not load|cannot be loaded|error)|"
     r"(?:cannot|failed to|could not) load (?:the )?(?:add[- ]in|macro)",
     "PowerPoint 加载项或宏错误", "可用 PowerPoint 安全模式对比；检查涉及的加载项或联系课件提供者。"),
    (r"(?:无法|無法|不能|未能).{0,10}(?:打开|開啟|读取|讀取|创建|建立)|"
     r"(?:cannot|could not|can't|unable to|failed to) (?:open|read|create)",
     "PowerPoint 打开、读取或创建错误", "可用 EveTech 的「开始打开测试」收集文件和 PowerPoint 证据。"),
    (r"(?:无法|無法|不能|未能).{0,16}(?:启动放映|開始放映|开始放映|播放幻灯片)|"
     r"(?:cannot|could not|can't|unable to|failed to) (?:start|run) (?:the )?slide show",
     "PowerPoint 放映启动错误", "先用空白课件测试能否放映，再确认原课件是否只在特定页面出错。"),
))
_GENERIC_ERROR = re.compile(
    r"出[现現](?:了)?(?:一个|一個)?(?:意外)?[错錯][误誤]|遇到.{0,10}(?:问题|問題|错误|錯誤)|"
    r"操作(?:失败|失敗)|[错錯][误誤](?:代码|代碼)|"
    r"something went wrong|encountered (?:an? )?(?:error|problem)|"
    r"error (?:occurred|code)|unexpected error|operation failed|\b0x[89a-f][0-9a-f]{7}\b|"
    r"^(?:microsoft powerpoint(?:\s*[-:：]\s*|\s+))?(?:error|错误|錯誤)$",
    re.IGNORECASE,
)
_SAVE_CONFIRMATION = re.compile(
    r"(?:是否|要|想).{0,14}(?:保存|儲存).{0,14}(?:更改|變更)|"
    r"不(?:保存|儲存).{0,24}(?:丢失|遺失|失去)|do you want to save (?:your |the )?changes",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class PowerPointError:
    hwnd: int
    pid: int
    title: str
    text: str
    action: str
    media: bool = False
_WM_GETTEXT = 0x000D
_READ_FLAGS = 0x0001 | 0x0002 | 0x0020  # BLOCK | ABORTIFHUNG | ERRORONEXIT
_TEXT_CAPACITY = 4096
_SCAN_BUDGET_SECONDS = 0.08
_WINDOW_CALLBACK = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM) if sys.platform == "win32" else None


@lru_cache(maxsize=1)
def _user32():
    api = ctypes.WinDLL("user32", use_last_error=True)
    api.EnumWindows.argtypes = (_WINDOW_CALLBACK, wintypes.LPARAM)
    api.EnumChildWindows.argtypes = (wintypes.HWND, _WINDOW_CALLBACK, wintypes.LPARAM)
    api.IsWindowVisible.argtypes = (wintypes.HWND,)
    api.GetClassNameW.argtypes = (wintypes.HWND, wintypes.LPWSTR, ctypes.c_int)
    api.GetWindowTextW.argtypes = (wintypes.HWND, wintypes.LPWSTR, ctypes.c_int)
    api.GetWindowThreadProcessId.argtypes = (wintypes.HWND, ctypes.POINTER(wintypes.DWORD))
    api.SendMessageTimeoutW.argtypes = (wintypes.HWND, wintypes.UINT, wintypes.WPARAM,
                                        wintypes.LPARAM, wintypes.UINT, wintypes.UINT,
                                        ctypes.POINTER(ctypes.c_size_t))
    api.SendMessageTimeoutW.restype = ctypes.c_ssize_t
    return api


def _native_dialogs():
    if sys.platform != "win32":
        return ()

    api = _user32()
    deadline = monotonic() + _SCAN_BUDGET_SECONDS
    names = {}
    dialogs = []

    def pid_for(handle):
        pid = wintypes.DWORD()
        api.GetWindowThreadProcessId(handle, ctypes.byref(pid))
        return pid.value

    def is_powerpoint(pid):
        if pid not in names:
            names[pid] = _process_basename(pid) if pid else ""
        return names[pid] == POWERPOINT_IMAGE

    def class_for(handle):
        buffer = ctypes.create_unicode_buffer(64)
        api.GetClassNameW(handle, buffer, len(buffer))
        return buffer.value

    @_WINDOW_CALLBACK
    def visit_dialog(handle, _unused):
        if monotonic() >= deadline:
            return False
        if not api.IsWindowVisible(handle):
            return True
        kind = class_for(handle).casefold()
        if kind not in _DIALOG_CLASSES and not kind.startswith("bosa_sdm_"):
            return True
        pid = pid_for(handle)
        if not is_powerpoint(pid):
            return True

        title = ctypes.create_unicode_buffer(_TEXT_CAPACITY)
        api.GetWindowTextW(handle, title, len(title))
        texts = []

        @_WINDOW_CALLBACK
        def visit_control(child, _unused_control):
            remaining_ms = int((deadline - monotonic()) * 1000)
            if remaining_ms <= 0:
                return False
            if (api.IsWindowVisible(child) and pid_for(child) == pid
                    and class_for(child) == "Static"):
                # GetWindowTextW only gets captions across processes. Ask the
                # standard label for its text, with a deadline for hung Office.
                buffer = ctypes.create_unicode_buffer(_TEXT_CAPACITY)
                copied = ctypes.c_size_t()
                if api.SendMessageTimeoutW(child, _WM_GETTEXT, len(buffer),
                                           ctypes.addressof(buffer), _READ_FLAGS,
                                           min(15, remaining_ms), ctypes.byref(copied)) and copied.value:
                    texts.append(buffer.value)
            return True

        api.EnumChildWindows(handle, visit_control, 0)
        dialogs.append((handle, pid, title.value, texts))
        return True

    api.EnumWindows(visit_dialog, 0)
    return dialogs


def _classify(hwnd, pid, caption, labels):
    lines = tuple(dict.fromkeys(text.strip() for text in labels if text.strip()))
    body = "\n".join(lines)
    text = body or caption.strip()
    # Group captions and labels that belong to the same confirmed dialog,
    # while retaining the actual label line breaks for the local record.
    if any(_MEDIA_WORD.search(line) and _FAILURE_WORD.search(line) for line in lines or (text,)):
        return PowerPointError(hwnd, pid, "PowerPoint 媒体报错", text, "", media=True)
    for pattern, title, action in _ERROR_FAMILIES:
        if pattern.search(text):
            return PowerPointError(hwnd, pid, title, text, action)
    if _GENERIC_ERROR.search(text) or (body and _FAILURE_WORD.search(body) and not _SAVE_CONFIRMATION.search(body)):
        return PowerPointError(hwnd, pid, "PowerPoint 其他报错", text,
                               "按报错原文核对操作。可尝试用另一份课件重复同一操作，判断是否只影响当前文件。")
    return None


def read_powerpoint_errors():
    """Return readable errors from visible native POWERPNT.EXE dialogs."""
    try:
        dialogs = _native_dialogs()
    except (AttributeError, OSError, TypeError, ValueError):
        return ()
    return tuple(error for dialog in dialogs if (error := _classify(*dialog)) is not None)
