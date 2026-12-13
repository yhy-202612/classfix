"""Pinned third-party installers shipped with the Windows application."""
import os

from .update import install_root, sha256_of

APO_INSTALLER = "EqualizerAPO-x64-1.4.2.exe"
APO_SHA256 = "7403be7427bbe1936a40dded082829b6e217fc4f5990fee5cba501f0ae055afa"


def open_apo_installer():
    path = install_root() / "tools" / APO_INSTALLER
    if not path.is_file() or path.is_symlink() or sha256_of(path) != APO_SHA256:
        raise OSError("随附安装程序缺失或校验失败。请重新下载完整包，或从官方页面安装。")
    # Let Windows and the vendor's interactive installer handle consent and devices.
    os.startfile(str(path))
