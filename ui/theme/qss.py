"""
Builds the application stylesheet from tokens. There is no hand-written QSS
file: every rule below is a function of the palette, so dark and light can
never drift apart.

Components mark themselves with the dynamic property `t9` (and variants);
the selectors here target those marks only.
"""
from ui.theme.tokens import CONTROL, FONT, RADIUS, SCROLLBAR, SIZE, SPACE


def build(p: dict) -> str:
    r, s, z, h = RADIUS, SPACE, SIZE, CONTROL
    return f"""
* {{
    font-family: "{FONT['ui']}";
    font-size: {z['md']}px;
    color: {p['text']};
    outline: none;
}}
QWidget {{ background: transparent; }}
QWidget[t9="window"] {{ background: {p['bg']}; }}
QWidget[t9="page"] {{ background: {p['bg']}; }}
QWidget[t9="sidebar"] {{ background: {p['bg']}; }}
QWidget[t9="titlebar"] {{ background: {p['bg']}; }}
QFrame[t9="divider"] {{ background: {p['border']}; border: none; }}

QToolTip {{
    background: {p['raised']}; color: {p['text']};
    border: 1px solid {p['border_strong']}; border-radius: {r['sm']}px;
    padding: {s['xs']}px {s['sm']}px; font-size: {z['sm']}px;
}}

/* ── text roles ──────────────────────────────────────────────────────── */
QLabel[role="display"] {{ font-size: {z['display']}px; font-weight: 600; letter-spacing: -0.5px; }}
QLabel[role="h1"]      {{ font-size: {z['xxl']}px; font-weight: 600; letter-spacing: -0.3px; }}
QLabel[role="h2"]      {{ font-size: {z['xl']}px; font-weight: 600; }}
QLabel[role="h3"]      {{ font-size: {z['lg']}px; font-weight: 600; }}
QLabel[role="strong"]  {{ font-weight: 600; }}
QLabel[role="body"]    {{ color: {p['text']}; }}
QLabel[role="muted"]   {{ color: {p['text_2']}; }}
QLabel[role="faint"]   {{ color: {p['text_3']}; font-size: {z['sm']}px; }}
QLabel[role="caption"] {{ color: {p['text_3']}; font-size: {z['xs']}px; font-weight: 600; letter-spacing: 0.6px; }}
QLabel[role="mono"]    {{ font-family: "{FONT['mono']}"; font-size: {z['sm']}px; color: {p['text_2']}; }}
QLabel[role="error"]   {{ color: {p['err']}; }}
QLabel[role="button"]    {{ font-weight: 500; }}
QLabel[role="button-sm"] {{ font-weight: 500; font-size: {z['sm']}px; }}
QLabel[role="link"]    {{ color: {p['text_2']}; text-decoration: underline; }}

/* ── surfaces ────────────────────────────────────────────────────────── */
QFrame[t9="card"] {{
    background: {p['surface']}; border: 1px solid {p['border']}; border-radius: {r['lg']}px;
}}
QFrame[t9="card"][flat="true"] {{ background: transparent; }}
QFrame[t9="popup"] {{
    background: {p['raised']}; border: 1px solid {p['border_strong']}; border-radius: {r['lg']}px;
}}
QFrame[t9="dialog"] {{
    background: {p['surface']}; border: 1px solid {p['border_strong']}; border-radius: {r['xl']}px;
}}
QFrame[t9="toast"] {{
    background: {p['invert_bg']}; border-radius: {r['md']}px;
}}
QFrame[t9="toast"] QLabel {{ color: {p['invert_text']}; }}
QFrame[t9="notice"] {{ background: {p['surface']}; border: 1px solid {p['border']}; border-radius: {r['md']}px; }}
QFrame[t9="notice"][tone="warn"] {{ background: {p['warn_soft']}; border-color: {p['warn_soft']}; }}
QFrame[t9="notice"][tone="err"]  {{ background: {p['err_soft']}; border-color: {p['err_soft']}; }}
QFrame[t9="notice"][tone="ok"]   {{ background: {p['ok_soft']}; border-color: {p['ok_soft']}; }}

QFrame[t9="tile"] {{
    background: {p['surface']}; border: 1px solid {p['border']}; border-radius: {r['lg']}px;
}}
QFrame[t9="tile"][hover="true"] {{ border-color: {p['border_strong']}; background: {p['raised']}; }}

/* ── rows ────────────────────────────────────────────────────────────── */
QFrame[t9="row"] {{ background: transparent; border: none; border-radius: {r['md']}px; }}
QFrame[t9="row"][hover="true"]    {{ background: {p['hover']}; }}
QFrame[t9="row"][selected="true"] {{ background: {p['active']}; }}
QFrame[t9="row"][dim="true"] QLabel {{ color: {p['text_3']}; }}
/* a control on a row: one step deeper than the row itself, whatever state the row is in */
QFrame[t9="row"] QPushButton[variant="ghost"]:hover,
QFrame[t9="row"] QPushButton[variant="ghost"]:pressed,
QFrame[t9="row"] QPushButton[variant="ghost"][open="true"] {{ background: {p['hover_deep']}; color: {p['text']}; }}

/* ── buttons ─────────────────────────────────────────────────────────── */
QPushButton[t9="button"] {{
    min-height: {h['h']}px; max-height: {h['h']}px;
    padding: 0; border-radius: {r['md']}px; border: 1px solid transparent;
}}
QPushButton[t9="button"][size="sm"] {{ min-height: {h['h_sm']}px; max-height: {h['h_sm']}px; }}
QPushButton[t9="button"][square="true"] {{ min-width: {h['h']}px; max-width: {h['h']}px; }}
QPushButton[t9="button"][square="true"][size="sm"] {{ min-width: {h['h_sm']}px; max-width: {h['h_sm']}px; }}

QPushButton[variant="primary"] {{ background: {p['invert_bg']}; color: {p['invert_text']}; }}
QPushButton[variant="primary"]:hover {{ background: {p['invert_hover']}; }}
QPushButton[variant="primary"]:disabled {{ background: {p['active']}; color: {p['text_3']}; }}

QPushButton[variant="secondary"] {{ background: {p['raised']}; border-color: {p['border_strong']}; }}
QPushButton[variant="secondary"]:hover {{ background: {p['hover']}; }}
QPushButton[variant="secondary"]:pressed {{ background: {p['active']}; }}
QPushButton[variant="secondary"]:disabled {{ color: {p['text_3']}; border-color: {p['border']}; }}

QPushButton[variant="ghost"] {{ background: transparent; color: {p['text_2']}; }}
QPushButton[variant="ghost"]:hover {{ background: {p['hover']}; color: {p['text']}; }}
QPushButton[variant="ghost"]:pressed {{ background: {p['active']}; }}
QPushButton[variant="ghost"]:disabled {{ color: {p['text_4']}; }}
QPushButton[variant="ghost"][checked_look="true"] {{ background: {p['active']}; color: {p['text']}; }}

QPushButton[variant="danger"] {{ background: transparent; color: {p['err']}; border-color: {p['border_strong']}; }}
QPushButton[variant="danger"]:hover {{ background: {p['err_soft']}; border-color: {p['err_soft']}; }}
QPushButton[variant="alert"] {{ background: transparent; }}
QPushButton[variant="alert"]:hover {{ background: {p['err_soft']}; }}
QPushButton[variant="danger-solid"] {{ background: {p['err']}; color: {p['on_err']}; }}
QPushButton[variant="danger-solid"]:hover {{ background: {p['err']}; border-color: {p['text']}; }}

QPushButton[chrome="true"], QPushButton[chrome="close"] {{
    border-radius: 0; min-height: 0; max-height: none; min-width: 0; max-width: none;
}}
QPushButton[chrome="close"]:hover {{ background: {p['err']}; }}

/* ── dropdown trigger ───────────────────────────────────────────────── */
QPushButton[t9="dropdown"] {{
    min-height: {h['h']}px; max-height: {h['h']}px; padding: 0; border-radius: {r['md']}px;
    background: {p['raised']}; border: 1px solid {p['border_strong']};
}}
QPushButton[t9="dropdown"]:hover {{ background: {p['hover']}; }}
QPushButton[t9="dropdown"][open="true"] {{ border-color: {p['focus']}; }}
QPushButton[t9="dropdown"]:disabled {{ color: {p['text_3']}; border-color: {p['border']}; }}
QPushButton[t9="dropdown"][variant="ghost"] {{ background: transparent; border-color: transparent; color: {p['text_2']}; }}
QPushButton[t9="dropdown"][variant="ghost"]:hover {{ background: {p['hover']}; color: {p['text']}; }}
QPushButton[t9="dropdown"][size="sm"] {{ min-height: {h['h_sm']}px; max-height: {h['h_sm']}px; }}

QFrame[t9="option"] {{ border-radius: {r['sm']}px; }}
QFrame[t9="option"][hover="true"] {{ background: {p['hover']}; }}
QFrame[t9="option"][kind="header"] QLabel {{ color: {p['text_3']}; font-size: {z['xs']}px; font-weight: 600; }}

/* ── inputs ──────────────────────────────────────────────────────────── */
QLineEdit[t9="input"], QPlainTextEdit[t9="input"] {{
    background: {p['surface']}; border: 1px solid {p['border_strong']};
    border-radius: {r['md']}px; padding: 0 {s['md'] - 2}px;
    selection-background-color: {p['selection']};
}}
QLineEdit[t9="input"] {{ min-height: {h['h'] - 2}px; max-height: {h['h'] - 2}px; }}
QPlainTextEdit[t9="input"] {{ padding: {s['sm']}px {s['md'] - 2}px; }}
QLineEdit[t9="input"]:focus, QPlainTextEdit[t9="input"]:focus {{ border-color: {p['focus']}; }}
QLineEdit[t9="input"]:disabled {{ color: {p['text_3']}; }}
QLineEdit[t9="input"][mono="true"], QPlainTextEdit[t9="input"][mono="true"] {{
    font-family: "{FONT['mono']}"; font-size: {z['sm']}px;
}}
QLineEdit[t9="input"][invalid="true"] {{ border-color: {p['err']}; }}
QLineEdit[t9="input"][bare="true"] {{ background: transparent; border-color: transparent; padding-left: 0; }}
QPlainTextEdit[t9="code"] {{
    background: {p['bg']}; border: 1px solid {p['border']}; border-radius: {r['md']}px;
    padding: {s['sm']}px; font-family: "{FONT['mono']}"; font-size: {z['sm']}px; color: {p['text_2']};
}}

/* ── segmented ──────────────────────────────────────────────────────── */
QWidget[t9="segmented"] {{ background: {p['surface']}; border: 1px solid {p['border']}; border-radius: {r['md']}px; }}
QPushButton[t9="segment"] {{
    min-height: {h['h_sm'] - 4}px; padding: 0 {s['md']}px; border-radius: {r['sm']}px;
    color: {p['text_2']}; font-weight: 500; border: none; background: transparent;
}}
QPushButton[t9="segment"]:hover {{ color: {p['text']}; }}
QPushButton[t9="segment"]:checked {{ background: {p['active']}; color: {p['text']}; }}

/* ── badges ─────────────────────────────────────────────────────────── */
QLabel[t9="badge"] {{
    padding: 1px {s['sm']}px; border-radius: {r['sm']}px; font-size: {z['xs']}px; font-weight: 600;
    background: {p['active']}; color: {p['text_2']};
}}
QLabel[t9="badge"][tone="ok"]   {{ background: {p['ok_soft']};   color: {p['ok']}; }}
QLabel[t9="badge"][tone="warn"] {{ background: {p['warn_soft']}; color: {p['warn']}; }}
QLabel[t9="badge"][tone="err"]  {{ background: {p['err_soft']};  color: {p['err']}; }}
QLabel[t9="badge"][tone="invert"] {{ background: {p['invert_bg']}; color: {p['invert_text']}; }}
QLabel[t9="kbd"] {{
    padding: 0 {s['xs'] + 1}px; border: 1px solid {p['border_strong']}; border-radius: {r['sm'] - 2}px;
    font-family: "{FONT['mono']}"; font-size: {z['xs']}px; color: {p['text_3']};
}}

/* ── progress ───────────────────────────────────────────────────────── */
QProgressBar[t9="progress"] {{
    background: {p['active']}; border: none; border-radius: 2px;
    min-height: 4px; max-height: 4px;
}}
QProgressBar[t9="progress"]::chunk {{ background: {p['text']}; border-radius: 2px; }}

/* ── scrolling ──────────────────────────────────────────────────────── */
QScrollArea {{ border: none; background: transparent; }}
QScrollArea > QWidget > QWidget {{ background: transparent; }}
QScrollBar:vertical {{ background: transparent; width: {SCROLLBAR}px; margin: 2px; }}
QScrollBar::handle:vertical {{ background: {p['border_strong']}; border-radius: 3px; min-height: 32px; }}
QScrollBar::handle:vertical:hover {{ background: {p['text_4']}; }}
QScrollBar:vertical:disabled, QScrollBar::handle:vertical:disabled {{ background: transparent; }}
QScrollBar:horizontal {{ background: transparent; height: 10px; margin: 2px; }}
QScrollBar::handle:horizontal {{ background: {p['border_strong']}; border-radius: 3px; min-width: 32px; }}
QScrollBar::add-line, QScrollBar::sub-line, QScrollBar::add-page, QScrollBar::sub-page {{
    background: none; border: none; width: 0; height: 0;
}}
""" + "".join(
        f'QLabel[fg="{k}"] {{ color: {v}; }}\n' for k, v in p.items() if not v.startswith("rgba")
    )
