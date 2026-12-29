"""Registers the bundled fonts with Qt once at startup."""
from PySide6.QtGui import QFont, QFontDatabase

from shared.bundle import asset
from ui.theme.tokens import FONT, SIZE

FILES = (
    "Inter-Regular.ttf", "Inter-Medium.ttf", "Inter-SemiBold.ttf",
    "JetBrainsMonoNL-Regular.ttf", "JetBrainsMonoNL-Medium.ttf",
)


def load() -> None:
    for name in FILES:
        QFontDatabase.addApplicationFont(str(asset("fonts", name)))


def ui(size: str = "md", weight: QFont.Weight = QFont.Weight.Normal) -> QFont:
    f = QFont(FONT["ui"])
    f.setPixelSize(SIZE[size])
    f.setWeight(weight)
    f.setHintingPreference(QFont.HintingPreference.PreferNoHinting)
    return f


def mono(size: str = "sm") -> QFont:
    f = QFont(FONT["mono"])
    f.setPixelSize(SIZE[size])
    return f
