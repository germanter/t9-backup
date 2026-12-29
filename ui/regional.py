"""
Dates and times in the device's own format: the short date and short time
from Windows' regional settings (e.g. 12/29/2026 3:49 PM), via QLocale.system().
"""
from datetime import datetime

from PySide6.QtCore import QDateTime, QLocale

from shared import fmt


def format_stamp(dt: datetime) -> str:
    loc = QLocale.system()
    qdt = QDateTime.fromMSecsSinceEpoch(int(dt.timestamp() * 1000))
    return loc.toString(qdt, loc.dateTimeFormat(QLocale.FormatType.ShortFormat))


def install() -> None:
    fmt.use_stamp_formatter(format_stamp)
