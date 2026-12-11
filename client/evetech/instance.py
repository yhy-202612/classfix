"""Single-instance handoff so opening the EXE reveals the background instance."""

import os
import socket
import sys
from pathlib import Path

import psutil

from PySide6.QtCore import QObject, QLockFile
from PySide6.QtNetwork import QLocalServer, QLocalSocket


def _is_packaged_app(exe):
    return (exe.is_absolute() and exe.is_file() and (exe.parent / "_internal").is_dir()
            and (exe.parent / (exe.stem.lower() + "-package.json")).is_file())


class SingleInstance(QObject):
    def __init__(self, name, lock_path, on_message, parent=None):
        super().__init__(parent)
        self.name = name
        path = Path(lock_path)
        path.parent.mkdir(parents=True, exist_ok=True)
        self.lock_path = path
        self.lock = self._new_lock()
        self.server = QLocalServer(self)
        self.server.newConnection.connect(self._receive)
        self.on_message = on_message
        self.startup_error = None

    def listen(self):
        """Distinguish a held lock from failures to create the lock or server."""
        self.startup_error = None
        result = self._try_start()
        if result != "blocked":
            return result
        probe = QLocalSocket()
        probe.connectToServer(self.name)
        if probe.waitForConnected(1500):
            probe.write(b"show")
            probe.waitForBytesWritten(1000)
            probe.disconnectFromServer()
            return "handoff"
        # A crash or forced shutdown can leave the lock file behind even
        # though no local server exists. Recover it instead of silently
        # exiting forever on every later launch.
        recovered = self.lock.removeStaleLockFile()
        if not recovered and self._lock_owner_is_gone():
            # A failed QLockFile attempt can keep an open Windows handle on
            # the stale file. Destroy it before deleting and recreating it.
            old_lock = self.lock
            self.lock = None
            del old_lock
            try:
                self.lock_path.unlink(missing_ok=True)
                recovered = True
            except OSError:
                recovered = False
            self.lock = self._new_lock()
        return self._try_start() if recovered else "blocked"

    def _try_start(self):
        if self.lock.tryLock(0):
            if self._start_server():
                return "primary"
            self.startup_error = ("server", self.server.errorString())
            return "error"
        error = self.lock.error()
        if error == QLockFile.LockError.LockFailedError:
            return "blocked"
        self.startup_error = ("lock", error.name)
        return "error"

    def lock_owner(self):
        """占着锁的进程号与版本线索，用于给用户一句可操作的提示。"""
        try:
            info = self.lock.getLockInfo()
            return int(info[0]) if info else None
        except (OSError, TypeError, ValueError):
            return None

    def replacement_candidate(self):
        """Identify only the local, same-user packaged app holding this lock."""
        if sys.platform != "win32":
            return None
        try:
            info = self.lock.getLockInfo()
            if not info or info[1].casefold() not in {"", socket.gethostname().casefold()}:
                return None
            pid = int(info[0])
            if pid <= 0 or pid == os.getpid():
                return None
            process = psutil.Process(pid)
            if process.username().casefold() != psutil.Process().username().casefold():
                return None
            exe = Path(process.exe())
            if exe.name.casefold() not in {"evetech.exe", "classfix.exe"} or not _is_packaged_app(exe):
                return None
            return pid, process.create_time(), str(exe)
        except (OSError, TypeError, ValueError, IndexError, psutil.Error):
            return None

    def close_blocking_instance(self, expected):
        """Recheck identity after confirmation and wait until the process exits."""
        if not expected or self.replacement_candidate() != expected:
            return False
        pid, created, _exe = expected
        try:
            process = psutil.Process(pid)
            if process.create_time() != created:
                return False
            process.terminate()  # psutil checks for PID reuse before termination.
            process.wait(timeout=5)
        except psutil.NoSuchProcess:
            return True
        except (OSError, psutil.Error):
            return False
        return True

    def _new_lock(self):
        lock = QLockFile(str(self.lock_path))
        lock.setStaleLockTime(5000)
        return lock

    def _lock_owner_is_gone(self):
        try:
            import psutil
            info = self.lock.getLockInfo()
            return bool(info) and not psutil.pid_exists(int(info[0]))
        except (ImportError, OSError, TypeError, ValueError):
            return False

    def _start_server(self):
        QLocalServer.removeServer(self.name)
        if self.server.listen(self.name):
            return True
        self.lock.unlock()
        return False

    def _receive(self):
        while self.server.hasPendingConnections():
            socket = self.server.nextPendingConnection()
            if socket.waitForReadyRead(300):
                self.on_message(bytes(socket.readAll()).decode("utf-8", "replace"))
            socket.disconnectFromServer()
