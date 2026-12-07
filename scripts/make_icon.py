"""Draw the app icon and write assets/icon.png + assets/icon.icns (macOS)."""
import math, os, shutil, subprocess, sys
from PyQt5.QtCore import Qt, QPointF, QRectF
from PyQt5.QtGui import QColor, QGuiApplication, QImage, QPainter, QPainterPath, QPen, QPolygonF

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "assets")


def draw(size):
    """A compass over a calendar strip: where everyone is headed, and when."""
    img = QImage(size, size, QImage.Format_ARGB32)
    img.fill(Qt.transparent)
    p = QPainter(img)
    p.setRenderHint(QPainter.Antialiasing)
    s = size / 1024

    bg = QPainterPath()
    bg.addRoundedRect(QRectF(100 * s, 100 * s, 824 * s, 824 * s), 185 * s, 185 * s)
    p.fillPath(bg, QColor("#E8B146"))              # Hunyadi Yellow

    # three timeline bars along the bottom, like the Gantt
    p.setPen(Qt.NoPen)
    for i, (x, w, c) in enumerate(((210, 300, "#55AE9C"), (420, 240, "#2F6DA8"), (290, 330, "#F7F5EF"))):
        p.setBrush(QColor(c))
        p.drawRoundedRect(QRectF(x * s, (700 + i * 58) * s, w * s, 38 * s), 19 * s, 19 * s)

    # the compass
    cx, cy, r = 512 * s, 410 * s, 230 * s
    p.setBrush(QColor("#F7F5EF"))
    p.drawEllipse(QPointF(cx, cy), r, r)
    p.setPen(QPen(QColor("#E3D6BA"), 14 * s))
    p.setBrush(Qt.NoBrush)
    p.drawEllipse(QPointF(cx, cy), r - 34 * s, r - 34 * s)
    p.setPen(Qt.NoPen)
    tilt = math.radians(35)

    def needle(angle, colour):
        tip = QPointF(cx + math.sin(angle) * (r - 60 * s), cy - math.cos(angle) * (r - 60 * s))
        side = 46 * s
        left = QPointF(cx + math.cos(angle) * side, cy + math.sin(angle) * side)
        right = QPointF(cx - math.cos(angle) * side, cy - math.sin(angle) * side)
        p.setBrush(QColor(colour))
        p.drawPolygon(QPolygonF([tip, left, right]))

    needle(tilt, "#2F6DA8")
    needle(tilt + math.pi, "#C9534A")
    p.setBrush(QColor("#2A2110"))
    p.drawEllipse(QPointF(cx, cy), 22 * s, 22 * s)
    p.end()
    return img


if __name__ == "__main__":
    app = QGuiApplication(sys.argv)
    os.makedirs(ROOT, exist_ok=True)
    draw(1024).save(os.path.join(ROOT, "icon.png"))
    if sys.platform == "darwin":
        iconset = os.path.join(ROOT, "icon.iconset")
        os.makedirs(iconset, exist_ok=True)
        for n in (16, 32, 128, 256, 512):
            draw(n).save(os.path.join(iconset, f"icon_{n}x{n}.png"))
            draw(n * 2).save(os.path.join(iconset, f"icon_{n}x{n}@2x.png"))
        subprocess.run(["iconutil", "-c", "icns", iconset,
                        "-o", os.path.join(ROOT, "icon.icns")], check=True)
        shutil.rmtree(iconset)
    print("wrote icon to", os.path.abspath(ROOT))
