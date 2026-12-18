"""Render a QR code locally with Qt; no image is sent to a third party."""
from PySide6.QtGui import QColor, QImage

from ..qrcodegen import QrCode


def qr_image(text, scale=6, border=4):
    code = QrCode.encode_text(text, QrCode.Ecc.MEDIUM)
    size = code.get_size()
    width = (size + border * 2) * scale
    image = QImage(width, width, QImage.Format.Format_RGB32)
    image.fill(QColor("#ffffff"))
    dark = QColor("#000000")
    for y in range(size):
        for x in range(size):
            if code.get_module(x, y):
                left = (x + border) * scale
                top = (y + border) * scale
                for py in range(top, top + scale):
                    for px in range(left, left + scale):
                        image.setPixelColor(px, py, dark)
    return image
