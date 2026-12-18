"""Temporary LAN file-transfer service for EveTech.

The service binds one explicit IPv4 address, serves a self-contained phone
page, and accepts one paired browser per session.  The pairing token lives in
the URL fragment; it is exchanged once for an HttpOnly session cookie.  Files
are streamed to disk and never opened, executed, or logged.
"""
from __future__ import annotations

import hmac
import ipaddress
import json
import os
import re
import secrets
import shutil
import socket
import threading
import time
from datetime import datetime
from http.cookies import CookieError, SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from time import monotonic
from urllib.parse import parse_qs, quote, unquote, urlsplit

import psutil

DEFAULT_MAX_FILE_BYTES = 4 * 1024 ** 3
DEFAULT_MAX_SESSION_BYTES = 8 * 1024 ** 3
DEFAULT_MAX_INCOMING_FILES = 64
DEFAULT_MAX_PARALLEL_UPLOADS = 2
DEFAULT_IDLE_SECONDS = 30 * 60
COOKIE_NAME = "evetech_transfer"
MAX_FILENAME_CHARS = 200
DOWNLOAD_TRACKING_SECONDS = 30
_RESERVED_NAMES = {
    "CON", "PRN", "AUX", "NUL",
    *(f"COM{i}" for i in range(1, 10)),
    *(f"LPT{i}" for i in range(1, 10)),
}
_SAFE_ID = re.compile(r"[0-9a-f]{16}\Z")
_DOWNLOAD_TOKEN = re.compile(r"[0-9a-f]{16,64}\Z")


class TransferRequestError(Exception):
    def __init__(self, status, code):
        super().__init__(code)
        self.status = status
        self.code = code


class NativeTransferError(RuntimeError):
    pass


def local_ipv4_addresses():
    """Return usable LAN IPv4 addresses, physical/private adapters first."""
    try:
        interfaces = psutil.net_if_addrs()
        stats = psutil.net_if_stats()
    except Exception:
        return []
    found = []
    virtual_words = ("vethernet", "hyper-v", "wsl", "docker", "virtualbox",
                     "vmware", "vmnet", "tunnel", "tailscale", "zerotier", "tap", "loopback")
    physical_words = ("wi-fi", "wifi", "wlan", "ethernet", "以太网", "无线")
    for name, entries in interfaces.items():
        status = stats.get(name)
        if status is not None and not status.isup:
            continue
        for entry in entries:
            if entry.family != socket.AF_INET:
                continue
            address = entry.address
            try:
                parsed = ipaddress.ip_address(address)
            except ValueError:
                continue
            if parsed.is_loopback or parsed.is_link_local or parsed.is_multicast or parsed.is_unspecified:
                continue
            lowered = f"{name} {entry.address}".lower()
            score = 0
            if parsed.is_private:
                score += 100
            if any(word in lowered for word in physical_words):
                score += 40
            if any(word in lowered for word in virtual_words):
                score -= 60
            found.append((score, name, address))
    found.sort(key=lambda item: (-item[0], item[1], item[2]))
    result = []
    seen = set()
    for _score, name, address in found:
        if address in seen:
            continue
        seen.add(address)
        result.append((name, address))
    return result


def validate_filename(name):
    """Reject names that Windows would reinterpret or that escape the folder."""
    if not isinstance(name, str) or not name or len(name) > MAX_FILENAME_CHARS:
        raise ValueError("bad_name")
    if name != name.strip() or name.startswith("."):
        # Leading-dot names are legal on Windows, but reject them to avoid
        # collisions with the temporary ".part" files and hidden-file surprises.
        if name in (".", "..") or name.startswith("."):
            raise ValueError("bad_name")
    if any(ord(char) < 32 or ord(char) == 127 for char in name):
        raise ValueError("bad_name")
    if any(char in name for char in '/\\:'):
        raise ValueError("bad_name")
    if name.endswith(".") or name.endswith(" "):
        raise ValueError("bad_name")
    if Path(name).name != name:
        raise ValueError("bad_name")
    stem = name.split(".", 1)[0].strip().upper()
    if stem in _RESERVED_NAMES:
        raise ValueError("bad_name")
    return name


def unique_destination(directory, name):
    """Return a non-existing path in *directory* without overwriting files."""
    candidate = directory / name
    if not candidate.exists():
        return candidate
    path = Path(name)
    stem, suffix = path.stem, path.suffix
    for index in range(1, 10000):
        stamp = f" ({index})"
        room = MAX_FILENAME_CHARS - len(stamp) - len(suffix)
        candidate = directory / (stem[:room] + stamp + suffix)
        if not candidate.exists():
            return candidate
    raise OSError("no free destination name")


def _replace_suffix(name, index):
    path = Path(name)
    return f"{path.stem} ({index}){path.suffix}"


def _disposition(name):
    fallback = "".join(char if 32 <= ord(char) < 127 and char not in '"\\' else "_" for char in name)
    fallback = fallback.strip() or "download"
    return f"attachment; filename=\"{fallback}\"; filename*=UTF-8''{quote(name, safe='')}"


PAGE_HTML = r"""<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<title>EveTech 文件传输</title>
<style>
:root{color-scheme:light;--ink:#15243a;--muted:#5e6d83;--bg:#f2f6fc;--card:#fff;--line:#d9e4f3;--accent:#1f63c7;--accent2:#154b9b;--ok:#177154;--warn:#9a5a08;--bad:#b32d2d}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--ink);font:16px/1.55 system-ui,-apple-system,"Segoe UI","Microsoft YaHei",sans-serif}
main{max-width:680px;margin:0 auto;padding:20px 16px 36px}h1{font-size:25px;margin:4px 0 2px}p{margin:6px 0}.muted{color:var(--muted);font-size:14px}
.card{background:var(--card);border:1px solid var(--line);border-radius:16px;padding:18px;margin-top:14px;box-shadow:0 6px 22px rgba(24,62,112,.06)}
.row{display:flex;gap:10px;align-items:center;flex-wrap:wrap}.grow{flex:1;min-width:0}
button,.pick{appearance:none;border:1px solid var(--accent);border-radius:10px;padding:11px 16px;font:inherit;font-weight:650;background:var(--accent);color:#fff;cursor:pointer}
button:active,.pick:active{background:var(--accent2)}button:disabled{opacity:.45;cursor:not-allowed}.secondary{background:#fff;color:var(--accent)}
.badge{display:inline-block;border-radius:999px;padding:3px 10px;font-size:13px;background:#e4efff;color:var(--accent2);font-weight:650}
.list{list-style:none;padding:0;margin:10px 0 0}.list li{display:flex;flex-wrap:wrap;gap:10px;align-items:center;padding:11px 0;border-top:1px solid var(--line)}.list li:first-child{border-top:0}
.name{flex:1;min-width:0;overflow-wrap:anywhere;font-weight:600}.meta{color:var(--muted);font-size:13px;white-space:nowrap}
a.dl{text-decoration:none;background:#fff;border:1px solid var(--accent);color:var(--accent);border-radius:9px;padding:7px 12px;font-weight:650;white-space:nowrap}
a.dl[aria-disabled=true]{opacity:.5;pointer-events:none}
.dl-track{display:flex;flex:1 0 100%;min-width:0;align-items:center;gap:10px}.dl-track progress{flex:1;min-width:80px}.dl-track .meta{white-space:normal}
.note{padding:12px 14px;border-radius:12px;background:#fff7e8;color:var(--warn);border:1px solid #f2d8a4;font-size:14px}
.err{padding:12px 14px;border-radius:12px;background:#fff0f0;color:var(--bad);border:1px solid #f2c3c3;font-size:14px}
progress{width:100%;height:8px;accent-color:var(--accent)}.hidden{display:none!important}
input[type=file]{position:absolute;width:1px;height:1px;opacity:0;pointer-events:none}
</style>
</head>
<body>
<main>
  <h1>EveTech 文件传输</h1>
  <p class="muted">电脑与本机之间直接传输 · 仅限同一可信局域网</p>
  <div id="message" class="card"><span class="badge">正在连接</span><p id="messageText" class="muted">正在验证二维码…</p></div>
  <section id="app" class="hidden">
    <div class="card">
      <div class="row"><strong class="grow">发送文件到电脑</strong><span id="quota" class="meta"></span></div>
      <p class="muted">选择文件后会直接上传到电脑的 EveTech 接收文件夹。</p>
      <input id="picker" type="file" multiple>
      <div class="row"><label class="pick" for="picker">选择文件</label><span id="uploadStatus" class="muted">尚未选择</span></div>
      <progress id="uploadProgress" class="hidden" max="100" value="0"></progress>
      <ul id="uploads" class="list"></ul>
    </div>
    <div class="card">
      <div class="row"><strong class="grow">电脑共享的文件</strong><button id="refresh" class="secondary" type="button">刷新列表</button></div>
      <p class="muted">点击文件名下载。传输时请保持电脑上的文件传输页面打开。</p>
      <ul id="files" class="list"></ul>
    </div>
    <div id="receivedCard" class="card hidden">
      <strong>已发送到电脑</strong>
      <ul id="received" class="list"></ul>
    </div>
    <div class="note">仅限同一 Wi-Fi、热点或网线连接使用；不是加密传输。用完请关闭电脑上的文件传输会话。</div>
  </section>
</main>
<script>
(() => {
  "use strict";
  const pairing = decodeURIComponent(location.hash.slice(1));
  if (pairing) history.replaceState(null, "", location.pathname);
  let csrf = "";
  let files = [];
  const downloads = new Map();
  let downloadPoll = 0;
  let downloadPolling = false;
  const $ = id => document.getElementById(id);
  const fmt = n => {
    if (!Number.isFinite(n)) return "";
    const units = ["B","KB","MB","GB","TB"];
    let i = 0;
    while (n >= 1024 && i < units.length - 1) { n /= 1024; i++; }
    return (i ? n.toFixed(1) : String(n)) + " " + units[i];
  };
  const showError = text => {
    $("message").className = "card err";
    $("messageText").textContent = text;
  };
  const fail = async (response) => {
    let code = "";
    try { code = (await response.json()).error || ""; } catch (_) {}
    const known = {
      invalid_pairing: "二维码已失效或已被使用，请在电脑上点击「重新开始」生成新的二维码。",
      device_in_use: "已有一台设备连接，请在电脑上结束会话后重新扫码。",
      session_expired: "本次传输会话已结束或已过期，请重新扫码。",
      too_large: "文件超过大小限制。",
      quota: "本次会话的接收空间不足。",
      bad_name: "文件名不符合 Windows 要求，请重命名后再试。",
      storage: "电脑端保存失败，请检查磁盘空间后重试。",
      busy: "电脑正在接收其他文件，请稍后再试。",
    };
    throw new Error(known[code] || "请求失败（" + response.status + "）");
  };
  async function api(path, options) {
    const response = await fetch(path, options || {});
    if (!response.ok) await fail(response);
    return response.json();
  }
  function renderList(element, items, kind) {
    element.textContent = "";
    if (!items.length) {
      const li = document.createElement("li");
      li.className = "muted";
      li.textContent = kind === "outgoing" ? "电脑尚未选择共享文件。" : "还没有收到文件。";
      element.appendChild(li);
      return;
    }
    for (const item of items) {
      const li = document.createElement("li");
      const name = document.createElement("span");
      name.className = "name";
      name.textContent = item.name;
      li.appendChild(name);
      const meta = document.createElement("span");
      meta.className = "meta";
      meta.textContent = fmt(item.size);
      li.appendChild(meta);
      if (kind === "outgoing") {
        li.dataset.id = item.id;
        const link = document.createElement("a");
        link.className = "dl";
        link.textContent = "下载";
        link.href = "/api/file/" + encodeURIComponent(item.id);
        link.download = item.name;
        link.dataset.id = item.id;
        li.appendChild(link);
        const track = document.createElement("div");
        track.className = "dl-track hidden";
        const bar = document.createElement("progress");
        bar.max = 100;
        bar.value = 0;
        bar.setAttribute("aria-label", "下载进度：" + item.name);
        const detail = document.createElement("span");
        detail.className = "meta";
        track.append(bar, detail);
        li.appendChild(track);
      }
      element.appendChild(li);
    }
  }
  function renderDownloadStates() {
    for (const item of files) renderDownloadState(item.id);
  }
  function syncDownloadPolling() {
    const active = [...downloads.values()].some(entry => entry.state === "awaiting" || entry.state === "downloading");
    if (active && !downloadPoll) downloadPoll = setInterval(pollDownloads, 300);
    if (!active && downloadPoll) { clearInterval(downloadPoll); downloadPoll = 0; }
  }
  async function pollDownloads() {
    if (downloadPolling) return;
    downloadPolling = true;
    try {
      const state = await api("/api/state");
      if (state.csrf) csrf = state.csrf;
      const tracked = new Map((state.downloads || []).map(item => [item.token, item]));
      for (const [id, entry] of downloads) {
        if (entry.state !== "awaiting" && entry.state !== "downloading") continue;
        const wire = tracked.get(entry.token);
        if (wire) {
          entry.loaded = Math.max(0, Number(wire.sent) || 0);
          entry.total = Math.max(0, Number(wire.size) || entry.total);
          entry.state = ["done", "stopped"].includes(wire.state) ? wire.state : "downloading";
          entry.failures = 0;
        } else if (entry.state === "awaiting" && Date.now() - entry.started > 30000) {
          entry.state = "error";
          entry.error = "下载没有开始，请重新点击下载。";
        } else if (entry.state === "downloading" && Date.now() - entry.started > 3000) {
          entry.state = "error";
          entry.error = "下载已中断，可重新点击下载。";
        }
        renderDownloadState(id);
      }
      syncDownloadPolling();
    } catch (error) {
      for (const [id, entry] of downloads) {
        if (entry.state !== "awaiting" && entry.state !== "downloading") continue;
        if (++entry.failures >= 3) {
          entry.state = "error";
          entry.error = "无法读取下载进度，请检查连接后重新下载。";
          renderDownloadState(id);
        }
      }
      syncDownloadPolling();
    } finally {
      downloadPolling = false;
    }
  }
  function renderDownloadState(id) {
    const row = Array.from($("files").children).find(li => li.dataset.id === id);
    if (!row) return;
    const track = row.querySelector(".dl-track");
    const bar = track.querySelector("progress");
    const detail = track.querySelector(".meta");
    const link = row.querySelector("a.dl");
    const entry = downloads.get(id);
    if (!entry) {
      track.classList.add("hidden");
      link.removeAttribute("aria-disabled");
      return;
    }
    track.classList.remove("hidden");
    detail.style.color = "";
    const total = entry.total || entry.size || 0;
    const percent = total ? Math.min(100, Math.floor(entry.loaded * 100 / total)) : 0;
    const active = entry.state === "awaiting" || entry.state === "downloading";
    link.setAttribute("aria-disabled", active ? "true" : "false");
    if (entry.state === "awaiting") {
      bar.removeAttribute("value");
      detail.textContent = "准备下载…";
    } else if (entry.state === "downloading") {
      bar.value = percent;
      detail.textContent = "下载中 " + percent + "% · " + fmt(entry.loaded) + " / " + fmt(total);
    } else if (entry.state === "done") {
      bar.value = 100;
      detail.textContent = "下载完成 · 100%";
      detail.style.color = "var(--ok)";
    } else if (entry.state === "stopped") {
      bar.value = percent;
      detail.textContent = "下载已取消或中断，可重新点击下载。";
      detail.style.color = "var(--warn)";
    } else {
      bar.value = percent;
      detail.textContent = entry.error || "下载失败，可重新点击下载。";
      detail.style.color = "var(--bad)";
    }
  }
  function startDownload(item) {
    const current = downloads.get(item.id);
    if (current && (current.state === "awaiting" || current.state === "downloading")) return;
    const random = new Uint32Array(4);
    if (window.crypto && window.crypto.getRandomValues) window.crypto.getRandomValues(random);
    else for (let i = 0; i < random.length; i++) random[i] = Math.floor(Math.random() * 0x100000000);
    const token = Array.from(random, value => value.toString(16).padStart(8, "0")).join("");
    downloads.set(item.id, {
      token, name: item.name, size: item.size, total: item.size, loaded: 0,
      state: "awaiting", error: "", failures: 0, started: Date.now(),
    });
    renderDownloadState(item.id);
    const link = document.createElement("a");
    link.href = "/api/file/" + encodeURIComponent(item.id) + "?track=" + token;
    link.download = item.name;
    link.hidden = true;
    document.body.appendChild(link);
    link.click();
    link.remove();
    syncDownloadPolling();
    pollDownloads();
  }
  async function refresh() {
    const state = await api("/api/state");
    if (state.csrf) csrf = state.csrf;
    files = state.outgoing || [];
    renderList($("files"), files, "outgoing");
    renderDownloadStates();
    renderList($("received"), state.incoming || [], "incoming");
    $("receivedCard").classList.toggle("hidden", !(state.incoming || []).length);
    $("quota").textContent = "剩余配额 " + fmt(Math.max(0, state.max_session_bytes - state.used_bytes));
  }
  async function uploadOne(file, index, total) {
    return new Promise((resolve, reject) => {
      const xhr = new XMLHttpRequest();
      xhr.open("POST", "/api/upload?name=" + encodeURIComponent(file.name));
      xhr.setRequestHeader("Content-Type", "application/octet-stream");
      xhr.setRequestHeader("X-EveTech-CSRF", csrf);
      xhr.upload.onprogress = event => {
        if (event.lengthComputable) {
          $("uploadProgress").value = Math.round(event.loaded / event.total * 100);
          $("uploadStatus").textContent = "上传中 " + (index + 1) + "/" + total + " · " + file.name + " · " + fmt(event.loaded) + "/" + fmt(event.total);
        }
      };
      xhr.onload = () => {
        let payload = {};
        try { payload = JSON.parse(xhr.responseText || "{}"); } catch (_) {}
        if (xhr.status >= 200 && xhr.status < 300) resolve(payload);
        else reject(new Error({
          too_large: "文件超过大小限制。", quota: "本次会话的接收空间不足。",
          bad_name: "文件名不符合 Windows 要求，请重命名后再试。",
          storage: "电脑端保存失败，请检查磁盘空间后重试。", busy: "电脑正在接收其他文件，请稍后再试。",
          session_expired: "本次传输会话已结束或已过期，请重新扫码。",
        }[payload.error] || "上传失败（" + xhr.status + "）"));
      };
      xhr.onerror = () => reject(new Error("网络中断，请确认手机和电脑仍在同一局域网。"));
      xhr.send(file);
    });
  }
  $("picker").addEventListener("change", async event => {
    const selected = Array.from(event.target.files || []);
    if (!selected.length) return;
    const list = $("uploads");
    $("uploadProgress").classList.remove("hidden");
    for (let i = 0; i < selected.length; i++) {
      const file = selected[i];
      const row = document.createElement("li");
      const name = document.createElement("span");
      name.className = "name"; name.textContent = file.name;
      const state = document.createElement("span");
      state.className = "meta"; state.textContent = "准备中";
      row.append(name, state); list.appendChild(row);
      try {
        const result = await uploadOne(file, i, selected.length);
        state.textContent = "已发送";
        state.style.color = "var(--ok)";
        if (result.name && result.name !== file.name) {
          name.textContent = result.name;
          name.title = "因同名文件已存在，已自动重命名";
        }
      } catch (error) {
        state.textContent = "失败";
        state.style.color = "var(--bad)";
        const rowNote = document.createElement("div");
        rowNote.className = "err"; rowNote.textContent = error.message;
        row.appendChild(rowNote);
      }
    }
    $("uploadProgress").value = 100;
    $("uploadStatus").textContent = "上传结束";
    event.target.value = "";
    await refresh().catch(showError);
  });
  $("refresh").addEventListener("click", () => {
    refresh().catch(error => { $("uploadStatus").textContent = error.message; });
  });
  $("files").addEventListener("click", event => {
    const link = event.target && event.target.closest ? event.target.closest("a.dl") : null;
    if (!link) return;
    event.preventDefault();
    const item = files.find(file => file.id === link.dataset.id);
    if (item) startDownload(item);
  });
  (async () => {
    try {
      if (!pairing) {
        await refresh();
        $("message").classList.add("hidden");
        $("app").classList.remove("hidden");
        return;
      }
      const paired = await api("/api/pair", {
        method: "POST",
        headers: {"Content-Type": "application/json"},
        body: JSON.stringify({token: pairing}),
      });
      csrf = paired.csrf || "";
      $("message").classList.add("hidden");
      $("app").classList.remove("hidden");
      await refresh();
    } catch (error) {
      showError(pairing ? (error.message || "无法连接电脑上的传输服务。")
                        : "请扫描电脑屏幕上的二维码，或粘贴完整传输链接。");
    }
  })();
})();
</script>
</body>
</html>
"""


class _TransferServer(ThreadingHTTPServer):
    daemon_threads = True
    block_on_close = False
    allow_reuse_address = True

    def __init__(self, address, session):
        self.session = session
        super().__init__(address, _TransferHandler)


class _TransferHandler(BaseHTTPRequestHandler):
    server_version = "EveTechTransfer"
    sys_version = ""
    protocol_version = "HTTP/1.0"
    timeout = 60

    def log_message(self, format, *args):  # noqa: A002 - BaseHTTPRequestHandler API
        pass

    def log_error(self, format, *args):  # noqa: A002
        pass

    @property
    def session(self):
        return self.server.session

    def _host_ok(self):
        expected = self.session.expected_host
        received = (self.headers.get("Host") or "").strip().lower()
        return hmac.compare_digest(received, expected)

    def _origin_ok(self):
        origin = self.headers.get("Origin")
        if origin is None:
            return True
        expected = "http://" + self.session.expected_host
        return hmac.compare_digest(origin.strip().lower(), expected)

    def _guard(self, auth=False):
        if not self._host_ok():
            raise TransferRequestError(403, "bad_host")
        if not self._origin_ok():
            raise TransferRequestError(403, "bad_origin")
        if self.session.expired:
            raise TransferRequestError(410, "session_expired")
        if auth and not self._authenticated():
            raise TransferRequestError(401, "not_paired")

    def _authenticated(self):
        raw = self.headers.get("Cookie") or ""
        cookies = SimpleCookie()
        try:
            cookies.load(raw)
        except CookieError:
            return False
        morsel = cookies.get(COOKIE_NAME)
        expected = self.session.device_token
        if morsel is None or not expected:
            return False
        return hmac.compare_digest(morsel.value, expected)

    def _csrf_ok(self):
        expected = self.session.csrf
        received = self.headers.get("X-EveTech-CSRF") or ""
        return bool(expected) and hmac.compare_digest(received, expected)

    def _common_headers(self):
        self.send_header("Cache-Control", "no-store")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Content-Security-Policy",
                         "default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; "
                         "img-src data:; connect-src 'self'; form-action 'none'; base-uri 'none'; frame-ancestors 'none'")

    def _send_json(self, status, payload):
        self._response_started = True
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self._common_headers()
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _send_html(self, status, content):
        self._response_started = True
        body = content.encode("utf-8")
        self.send_response(status)
        self._common_headers()
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        self._response_started = False
        try:
            if not self.path.startswith("/") or "://" in self.path:
                raise TransferRequestError(400, "bad_request")
            self._guard()
            path = urlsplit(self.path).path
            if path == "/":
                self._send_html(200, PAGE_HTML)
                return
            if path == "/favicon.ico":
                self._response_started = True
                self.send_response(204)
                self._common_headers()
                self.end_headers()
                return
            if path == "/api/state":
                self._guard(auth=True)
                self.session.touch()
                self._send_json(200, self.session.state_payload())
                return
            if path.startswith("/api/file/"):
                self._guard(auth=True)
                self.session.touch()
                file_id = unquote(path[len("/api/file/"):])
                if not _SAFE_ID.fullmatch(file_id):
                    raise TransferRequestError(404, "not_found")
                record = self.session.get_outgoing(file_id)
                if record is None:
                    raise TransferRequestError(404, "not_found")
                track = (parse_qs(urlsplit(self.path).query).get("track") or [""])[0]
                self._send_file(record, track)
                return
            raise TransferRequestError(404, "not_found")
        except TransferRequestError as error:
            if not self._response_started:
                self._send_json(error.status, {"error": error.code})
        except (BrokenPipeError, ConnectionResetError, TimeoutError, OSError):
            pass
        except Exception:
            if not self._response_started:
                self._send_json(500, {"error": "internal"})

    def _send_file(self, record, track=""):
        path = Path(record["path"])
        try:
            handle = path.open("rb")
        except OSError:
            raise TransferRequestError(404, "not_found")
        with handle:
            size = os.fstat(handle.fileno()).st_size
            self._response_started = True
            self.send_response(200)
            self._common_headers()
            self.send_header("Content-Type", "application/octet-stream")
            self.send_header("Content-Length", str(size))
            self.send_header("Content-Disposition", _disposition(record["name"]))
            self.end_headers()
            track = self.session.begin_download(record["name"], size, track)
            remaining = size
            completed = False
            try:
                while remaining > 0 and not self.session.closed:
                    chunk = handle.read(min(256 * 1024, remaining))
                    if not chunk:
                        break
                    self.wfile.write(chunk)
                    remaining -= len(chunk)
                    self.session.progress_download(track, size - remaining)
                completed = remaining == 0
            finally:
                self.session.finish_download(track, completed)
                if remaining:
                    self.close_connection = True

    def do_POST(self):
        self._response_started = False
        self._body_consumed = False
        try:
            if not self.path.startswith("/") or "://" in self.path:
                raise TransferRequestError(400, "bad_request")
            self._guard()
            parts = urlsplit(self.path)
            if parts.path == "/api/pair":
                self._pair()
                return
            if parts.path == "/api/upload":
                self._guard(auth=True)
                if not self._csrf_ok():
                    raise TransferRequestError(403, "bad_csrf")
                self._upload(parts.query)
                return
            raise TransferRequestError(404, "not_found")
        except TransferRequestError as error:
            if not self._response_started:
                if not self._body_consumed:
                    self._discard_small_body()
                self._send_json(error.status, {"error": error.code})
        except (BrokenPipeError, ConnectionResetError, TimeoutError, OSError):
            pass
        except Exception:
            if not self._response_started:
                self._send_json(500, {"error": "internal"})

    def _pair(self):
        if self.session.paired:
            raise TransferRequestError(403, "device_in_use")
        content_type = (self.headers.get("Content-Type") or "").split(";", 1)[0].strip().lower()
        if content_type != "application/json":
            raise TransferRequestError(400, "bad_request")
        length = self._content_length(4096)
        self._body_consumed = True
        try:
            payload = json.loads(self.rfile.read(length).decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            raise TransferRequestError(400, "bad_request")
        if not isinstance(payload, dict) or not isinstance(payload.get("token"), str):
            raise TransferRequestError(400, "bad_request")
        address = self.client_address[0] if self.client_address else ""
        csrf = self.session.pair(payload["token"], address)
        self._response_started = True
        body = json.dumps({"ok": True, "csrf": csrf}).encode("utf-8")
        self.send_response(200)
        self._common_headers()
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Set-Cookie", f"{COOKIE_NAME}={self.session.device_token}; HttpOnly; SameSite=Strict; Path=/")
        self.end_headers()
        self.wfile.write(body)

    def _upload(self, query):
        values = parse_qs(query, keep_blank_values=True)
        names = values.get("name") or []
        if len(names) != 1:
            raise TransferRequestError(400, "bad_name")
        name = names[0]
        content_type = (self.headers.get("Content-Type") or "").split(";", 1)[0].strip().lower()
        if content_type != "application/octet-stream":
            raise TransferRequestError(400, "bad_request")
        length = self._content_length(self.session.max_file_bytes)
        ticket = self.session.begin_upload(name, length)
        self._body_consumed = True
        upload_id = ticket["id"]
        handle = ticket["handle"]
        written = 0
        try:
            while written < length:
                if self.session.closed or self.session.expired:
                    raise TransferRequestError(410, "session_expired")
                chunk = self.rfile.read(min(256 * 1024, length - written))
                if not chunk:
                    raise TransferRequestError(400, "interrupted")
                handle.write(chunk)
                written += len(chunk)
                self.session.progress_upload(upload_id, written)
            if self.session.closed or self.session.expired:
                raise TransferRequestError(410, "session_expired")
            record = self.session.finish_upload(upload_id)
        except Exception:
            self.session.abort_upload(upload_id)
            raise
        self._send_json(200, {"ok": True, "id": record["id"], "name": record["name"], "size": record["size"]})

    def _content_length(self, limit):
        raw = self.headers.get("Content-Length")
        if raw is None or not raw.strip().isdigit():
            raise TransferRequestError(411, "length_required")
        length = int(raw)
        if length > limit:
            raise TransferRequestError(413, "too_large")
        return length

    def _discard_small_body(self):
        try:
            length = int((self.headers.get("Content-Length") or "").strip())
        except ValueError:
            return
        if not 0 < length <= 1024 * 1024:
            return
        remaining = length
        while remaining > 0:
            chunk = self.rfile.read(min(64 * 1024, remaining))
            if not chunk:
                break
            remaining -= len(chunk)

    def setup(self):
        super().setup()
        self.session.register_socket(self.connection)

    def finish(self):
        try:
            super().finish()
        finally:
            self.session.unregister_socket(self.connection)

    def do_OPTIONS(self):
        self._send_json(405, {"error": "method_not_allowed"})

    def do_PUT(self):
        self._send_json(405, {"error": "method_not_allowed"})


class NativeTransferSession:
    def __init__(self, bind_address="127.0.0.1", port=0, receive_root=None, incoming_dir=None,
                 max_file_bytes=DEFAULT_MAX_FILE_BYTES, max_session_bytes=DEFAULT_MAX_SESSION_BYTES,
                 max_incoming_files=DEFAULT_MAX_INCOMING_FILES, max_parallel_uploads=DEFAULT_MAX_PARALLEL_UPLOADS,
                 idle_seconds=DEFAULT_IDLE_SECONDS, clock=monotonic):
        try:
            parsed = ipaddress.ip_address(bind_address)
        except ValueError:
            raise NativeTransferError("传输地址无效")
        if parsed.version != 4 or parsed.is_unspecified or parsed.is_multicast:
            raise NativeTransferError("传输地址必须是本机具体的 IPv4 地址")
        self.bind_address = str(parsed)
        self.port = int(port)
        self.max_file_bytes = int(max_file_bytes)
        self.max_session_bytes = int(max_session_bytes)
        self.max_incoming_files = int(max_incoming_files)
        self.max_parallel_uploads = int(max_parallel_uploads)
        self.idle_seconds = float(idle_seconds)
        self._clock = clock
        self._lock = threading.RLock()
        self._server = None
        self._thread = None
        self._closed = True
        self._stopping = False
        self._sockets = set()
        self._outgoing = {}
        self._incoming = []
        self._active = {}
        self._downloads = {}
        self._received_bytes = 0
        self._pair_token = secrets.token_urlsafe(24)
        self._device_token = None
        self._csrf = None
        self._paired = False
        self._paired_address = None
        self._pair_failures = {}
        self._last_activity = self._clock()
        self.receive_root = Path(receive_root) if receive_root is not None else Path.home() / "Downloads" / "EveTech 文件传输"
        if incoming_dir is None:
            incoming_dir = self._create_session_directory()
        self.incoming_dir = Path(incoming_dir)
        self.incoming_dir.mkdir(parents=True, exist_ok=True)

    def _create_session_directory(self):
        root = self.receive_root
        root.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        for index in range(1000):
            name = stamp if index == 0 else f"{stamp}-{index + 1}"
            candidate = root / name
            try:
                candidate.mkdir()
                return candidate
            except FileExistsError:
                continue
        raise NativeTransferError("无法创建接收文件夹")

    @property
    def closed(self):
        return self._closed

    @property
    def running(self):
        with self._lock:
            return self._server is not None and not self._closed

    @property
    def paired(self):
        with self._lock:
            return self._paired

    @property
    def device_token(self):
        with self._lock:
            return self._device_token

    @property
    def csrf(self):
        with self._lock:
            return self._csrf

    @property
    def expected_host(self):
        return f"{self.bind_address}:{self.port}".lower()

    @property
    def expired(self):
        with self._lock:
            return not self._closed and (self._clock() - self._last_activity) > self.idle_seconds

    @property
    def url(self):
        if not self.running:
            return ""
        return f"http://{self.bind_address}:{self.port}/"

    @property
    def pair_url(self):
        with self._lock:
            if not self.running or not self._pair_token:
                return ""
            return f"http://{self.bind_address}:{self.port}/#{self._pair_token}"

    def touch(self):
        with self._lock:
            self._last_activity = self._clock()

    def start(self):
        with self._lock:
            if self._server is not None:
                raise NativeTransferError("传输会话已在运行")
            self._closed = False
            self._stopping = False
            self._last_activity = self._clock()
        try:
            server = _TransferServer((self.bind_address, self.port), self)
        except OSError as error:
            with self._lock:
                self._closed = True
            raise NativeTransferError("无法监听该地址或端口") from error
        self._server = server
        self.port = server.server_address[1]
        self._thread = threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.1},
                                        name="EveTechTransfer", daemon=True)
        self._thread.start()

    def stop(self):
        with self._lock:
            if self._stopping:
                return
            self._stopping = True
            self._closed = True
            server, self._server = self._server, None
            thread, self._thread = self._thread, None
            sockets = list(self._sockets)
            self._sockets.clear()
            self._pair_token = ""
            self._device_token = None
            self._csrf = None
            self._paired = False
            self._downloads.clear()
        if server is not None:
            try:
                server.shutdown()
            except Exception:
                pass
            try:
                server.server_close()
            except Exception:
                pass
        for sock in sockets:
            try:
                sock.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass
            try:
                sock.close()
            except OSError:
                pass
        if thread is not None and thread is not threading.current_thread():
            thread.join(timeout=1.0)
        # Let request threads notice the closed sockets and remove their own
        # temporary files.  Only force cleanup after they have had a moment.
        deadline = time.monotonic() + 1.5
        while time.monotonic() < deadline:
            with self._lock:
                if not self._active:
                    break
            time.sleep(0.02)
        with self._lock:
            leftovers = list(self._active.values())
            self._active.clear()
        for record in leftovers:
            try:
                record["handle"].close()
            except OSError:
                pass
            try:
                record["temp"].unlink(missing_ok=True)
            except OSError:
                pass
        try:
            for leftover in self.incoming_dir.glob(".evetech-*.part"):
                leftover.unlink(missing_ok=True)
            self.incoming_dir.rmdir()
        except OSError:
            pass

    def register_socket(self, sock):
        with self._lock:
            if self._closed:
                try:
                    sock.close()
                except OSError:
                    pass
                return
            self._sockets.add(sock)

    def unregister_socket(self, sock):
        with self._lock:
            self._sockets.discard(sock)

    def add_file(self, path):
        path = Path(path).expanduser()
        if not path.is_file():
            raise FileNotFoundError(path)
        resolved = path.resolve()
        with self._lock:
            for record in self._outgoing.values():
                if Path(record["path"]) == resolved:
                    return dict(record)
            file_id = secrets.token_hex(8)
            record = {"id": file_id, "name": path.name, "size": resolved.stat().st_size, "path": str(resolved)}
            self._outgoing[file_id] = record
            return dict(record)

    def remove_file(self, file_id):
        with self._lock:
            return self._outgoing.pop(file_id, None) is not None

    def get_outgoing(self, file_id):
        with self._lock:
            record = self._outgoing.get(file_id)
            return dict(record) if record is not None else None

    def state_payload(self):
        with self._lock:
            self._prune_downloads()
            return {
                "outgoing": [{"id": r["id"], "name": r["name"], "size": r["size"]} for r in self._outgoing.values()],
                "incoming": [dict(r) for r in self._incoming],
                "downloads": [dict(r) for r in self._downloads.values()],
                "max_file_bytes": self.max_file_bytes,
                "max_session_bytes": self.max_session_bytes,
                "used_bytes": self._received_bytes,
                "csrf": self._csrf or "",
            }

    def snapshot(self):
        with self._lock:
            self._prune_downloads()
            return {
                "running": self._server is not None and not self._closed,
                "paired": self._paired,
                "url": self.url,
                "pair_url": self.pair_url,
                "incoming_dir": str(self.incoming_dir),
                "outgoing": [{"id": r["id"], "name": r["name"], "size": r["size"]} for r in self._outgoing.values()],
                "incoming": [dict(r) for r in self._incoming],
                "active_uploads": [{"id": r["id"], "name": r["name"], "received": r["received"],
                                    "length": r["length"]} for r in self._active.values()],
                "active_downloads": [dict(r) for r in self._downloads.values()
                                     if r["state"] == "downloading"],
                "paired_address": self._paired_address,
                "expired": self.expired,
            }

    @property
    def has_active_uploads(self):
        with self._lock:
            return bool(self._active)

    def pair(self, token, address=""):
        with self._lock:
            if self._closed:
                raise TransferRequestError(410, "session_expired")
            if self.expired:
                raise TransferRequestError(410, "session_expired")
            if self._paired:
                raise TransferRequestError(403, "device_in_use")
            now = self._clock()
            failures = [stamp for stamp in self._pair_failures.get(address, []) if now - stamp < 300]
            self._pair_failures[address] = failures
            if len(failures) >= 10:
                raise TransferRequestError(429, "too_many_attempts")
            if not self._pair_token or not isinstance(token, str) or not hmac.compare_digest(token, self._pair_token):
                failures.append(now)
                raise TransferRequestError(403, "invalid_pairing")
            self._pair_token = ""
            self._device_token = secrets.token_urlsafe(32)
            self._csrf = secrets.token_urlsafe(24)
            self._paired = True
            self._paired_address = address
            self._last_activity = now
            return self._csrf

    def begin_upload(self, name, length):
        try:
            name = validate_filename(name)
        except ValueError:
            raise TransferRequestError(400, "bad_name")
        with self._lock:
            if self._closed or self.expired:
                raise TransferRequestError(410, "session_expired")
            if length > self.max_file_bytes:
                raise TransferRequestError(413, "too_large")
            if len(self._incoming) + len(self._active) >= self.max_incoming_files:
                raise TransferRequestError(429, "too_many_files")
            if len(self._active) >= self.max_parallel_uploads:
                raise TransferRequestError(429, "busy")
            active_bytes = sum(record["length"] for record in self._active.values())
            if self._received_bytes + active_bytes + length > self.max_session_bytes:
                raise TransferRequestError(413, "quota")
            try:
                free = shutil.disk_usage(self.incoming_dir).free
            except OSError:
                free = None
            if free is not None and free < length + 32 * 1024 * 1024:
                raise TransferRequestError(507, "storage")
            upload_id = secrets.token_hex(8)
            temp = self.incoming_dir / f".evetech-{upload_id}.part"
            flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_BINARY", 0)
            try:
                fd = os.open(temp, flags, 0o600)
                handle = os.fdopen(fd, "wb")
            except OSError:
                raise TransferRequestError(507, "storage")
            record = {"id": upload_id, "name": name, "temp": temp, "length": length,
                      "received": 0, "handle": handle}
            self._active[upload_id] = record
            return record

    def progress_upload(self, upload_id, received):
        with self._lock:
            record = self._active.get(upload_id)
            if record is not None:
                record["received"] = int(received)
                self._last_activity = self._clock()

    def _prune_downloads(self):
        cutoff = self._clock() - DOWNLOAD_TRACKING_SECONDS
        for token, record in list(self._downloads.items()):
            if record["state"] != "downloading" and (record.get("finished_at") or 0) < cutoff:
                self._downloads.pop(token, None)

    def begin_download(self, name, size, track=""):
        """Track bytes sent for the phone's in-page progress, without buffering the file."""
        with self._lock:
            self._prune_downloads()
            if not isinstance(track, str) or not _DOWNLOAD_TOKEN.fullmatch(track):
                track = secrets.token_hex(16)
            record = {"token": track, "name": name, "size": int(size), "sent": 0,
                      "state": "downloading", "finished_at": None}
            self._downloads[track] = record
            return track

    def progress_download(self, track, sent):
        with self._lock:
            record = self._downloads.get(track)
            if record is not None and record["state"] == "downloading":
                record["sent"] = min(max(0, int(sent)), record["size"])

    def finish_download(self, track, completed):
        with self._lock:
            record = self._downloads.get(track)
            if record is not None and record["state"] == "downloading":
                if completed:
                    record["sent"] = record["size"]
                record["state"] = "done" if completed else "stopped"
                record["finished_at"] = self._clock()

    def finish_upload(self, upload_id):
        with self._lock:
            record = self._active.pop(upload_id, None)
        if record is None:
            raise TransferRequestError(410, "session_expired")
        handle = record["handle"]
        try:
            handle.flush()
            if os.fstat(handle.fileno()).st_size != record["length"]:
                raise OSError("incomplete upload")
            handle.close()
            destination = self._commit_temp(record["temp"], record["name"])
        except OSError as error:
            try:
                handle.close()
            except OSError:
                pass
            try:
                record["temp"].unlink(missing_ok=True)
            except OSError:
                pass
            raise TransferRequestError(507, "storage") from error
        entry = {"id": secrets.token_hex(8), "name": destination.name, "size": record["length"]}
        with self._lock:
            self._received_bytes += record["length"]
            self._incoming.append(entry)
        return dict(entry)

    def _commit_temp(self, temp, name):
        for _ in range(10000):
            destination = unique_destination(self.incoming_dir, name)
            try:
                if os.name == "nt":
                    os.rename(temp, destination)
                else:
                    try:
                        os.link(temp, destination)
                        temp.unlink()
                    except FileExistsError:
                        raise
                    except OSError:
                        if destination.exists():
                            raise FileExistsError(destination)
                        os.rename(temp, destination)
                return destination
            except FileExistsError:
                # unique_destination() will advance to the next free suffix.
                continue
        raise OSError("no free destination name")

    def abort_upload(self, upload_id):
        with self._lock:
            record = self._active.pop(upload_id, None)
        if record is None:
            return
        try:
            record["handle"].close()
        except OSError:
            pass
        try:
            record["temp"].unlink(missing_ok=True)
        except OSError:
            pass
