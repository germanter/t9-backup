"""
Design tokens. The only place colours, sizes and radii are defined.
Components and the generated stylesheet read from here; pages never do.
"""

PALETTES = {
    "dark": {
        "bg": "#000000",
        "surface": "#0a0a0a",
        "raised": "#111111",
        "hover": "#161616",
        "active": "#1e1e1e",
        "hover_deep": "#2a2a2a",       # a hovered control on a hovered / selected row
        "border": "#1c1c1c",
        "border_strong": "#2b2b2b",
        "focus": "#5c5c5c",
        "text": "#f4f4f4",
        "text_2": "#a1a1a1",
        "text_3": "#6b6b6b",
        "text_4": "#3d3d3d",
        "invert_bg": "#f4f4f4",
        "invert_text": "#000000",
        "invert_hover": "#d6d6d6",
        "ok": "#22c55e",
        "warn": "#eab308",
        "err": "#ef4444",
        "ok_soft": "#0b1f12",
        "warn_soft": "#211b05",
        "err_soft": "#240b0b",
        "on_err": "#ffffff",
        "selection": "#2a2a2a",
        "scrim": "rgba(0, 0, 0, 190)",
    },
    "light": {
        "bg": "#ffffff",
        "surface": "#fafafa",
        "raised": "#ffffff",
        "hover": "#f3f3f3",
        "active": "#eaeaea",
        "hover_deep": "#dedede",
        "border": "#ebebeb",
        "border_strong": "#d9d9d9",
        "focus": "#9a9a9a",
        "text": "#0a0a0a",
        "text_2": "#525252",
        "text_3": "#8a8a8a",
        "text_4": "#c7c7c7",
        "invert_bg": "#0a0a0a",
        "invert_text": "#ffffff",
        "invert_hover": "#2b2b2b",
        "ok": "#16a34a",
        "warn": "#b88704",
        "err": "#dc2626",
        "ok_soft": "#eaf7ef",
        "warn_soft": "#fbf5e2",
        "err_soft": "#fdeeee",
        "on_err": "#ffffff",
        "selection": "#e3e3e3",
        "scrim": "rgba(255, 255, 255, 200)",
    },
}

FONT = {
    "ui": "Inter",
    "mono": "JetBrains Mono NL",      # NL = no ligatures: "-<" stays two characters
}

SIZE = {          # px
    "xs": 11,
    "sm": 12,
    "md": 13,
    "lg": 15,
    "xl": 20,
    "xxl": 26,
    "display": 34,
}

SPACE = {"xxs": 2, "xs": 4, "sm": 8, "md": 12, "lg": 16, "xl": 24, "xxl": 32, "xxxl": 48}

# The one distance between an icon and the text it labels - everywhere.
SPACE["gap"] = SPACE["sm"]

RADIUS = {"sm": 6, "md": 8, "lg": 12, "xl": 16}

# Logo corner radius as a fraction of its size, so it rounds the same at 30 px and at 96 px.
LOGO_RADIUS = 0.22

SCROLLBAR = 10   # px; its gutter is always reserved (layout.scroll_area)

CONTROL = {"h": 34, "h_sm": 28, "icon": 16, "icon_sm": 14, "gap": SPACE["gap"]}

MOTION = {"toast_ms": 3200}
