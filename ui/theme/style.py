"""
Base widget style: Fusion (identical on every OS) plus T9's own hints -
a small "•" for password masks instead of the platform's big "●".
"""
from PySide6.QtWidgets import QProxyStyle, QStyle

PASSWORD_CHAR = 0x2022            # •


class T9Style(QProxyStyle):
    def __init__(self):
        super().__init__("Fusion")

    def styleHint(self, hint, option=None, widget=None, data=None):
        if hint == QStyle.StyleHint.SH_LineEdit_PasswordCharacter:
            return PASSWORD_CHAR
        if hint == QStyle.StyleHint.SH_LineEdit_PasswordMaskDelay:
            return 0
        return super().styleHint(hint, option, widget, data)
