"""화면 모양: 색, 글꼴, 버튼, 체크 표시."""

import sys
import tkinter as tk
from tkinter import font, ttk

ACCENT, ACCENT_DARK, TEXT, MUTED = "#5b4bd6", "#4738b8", "#1d1d24", "#6f6d7a"
BG, SIDE, LINE, SELECT = "#ffffff", "#f4f3f8", "#e6e4ee", "#ece9ff"


def apply(window):
    """어느 운영체제에서나 색이 같게 나오는 'clam' 모양을 바탕으로 꾸밉니다."""
    style = ttk.Style(window)
    style.theme_use("clam")
    base = font.nametofont("TkDefaultFont")
    if sys.platform == "win32":
        base.configure(family="맑은 고딕", size=10)
    family, size = base.actual("family"), base.actual("size")
    step = 1 if size > 0 else -1  # 크기가 음수면 픽셀 단위입니다.
    window.configure(bg=BG)
    style.configure(".", background=BG, foreground=TEXT, bordercolor=LINE, lightcolor=BG, darkcolor=BG,
                    troughcolor=BG, focuscolor=ACCENT, font=base)
    style.configure("TButton", padding=(14, 6), background=BG, bordercolor="#d5d3e0", relief="solid")
    style.map("TButton", background=[("active", SIDE)], foreground=[("disabled", "#b6b4c0")])
    style.configure("Small.TButton", padding=(8, 3), width=0)
    style.configure("Primary.TButton", background=ACCENT, foreground="white", bordercolor=ACCENT,
                    lightcolor=ACCENT, darkcolor=ACCENT, padding=(24, 9), font=(family, size, "bold"))
    style.map("Primary.TButton", background=[("disabled", "#c9c5ea"), ("active", ACCENT_DARK)],
              foreground=[("disabled", "white")], lightcolor=[("disabled", "#c9c5ea"), ("active", ACCENT_DARK)],
              darkcolor=[("disabled", "#c9c5ea"), ("active", ACCENT_DARK)],
              bordercolor=[("disabled", "#c9c5ea")])
    style.configure("Accent.TButton", foreground=ACCENT, bordercolor=ACCENT, font=(family, size, "bold"))
    style.configure("TMenubutton", arrowsize=4, padding=(14, 6), background=BG, bordercolor="#d5d3e0", relief="solid")
    style.map("TMenubutton", background=[("active", SIDE)], foreground=[("disabled", "#b6b4c0")])
    style.configure("Title.TLabel", font=(family, size + 6 * step, "bold"))
    style.configure("Muted.TLabel", foreground=MUTED)
    style.configure("Banner.TLabel", background=SELECT, foreground=ACCENT_DARK, padding=(12, 7))
    style.map("TCombobox", fieldbackground=[("readonly", BG)], selectbackground=[("readonly", BG)],
              selectforeground=[("readonly", TEXT)])
    line = font.Font(font=base).metrics("linespace")
    style.configure("Treeview", background=BG, fieldbackground=BG, borderwidth=0, rowheight=line + 10)
    style.map("Treeview", background=[("selected", SELECT)], foreground=[("selected", TEXT)])
    style.layout("Treeview", [("Treeview.treearea", {"sticky": "nswe"})])
    return (family, size, "bold")


def checkbox_images(window):
    """체크됨·안 됨·일부. 글자(☑) 대신 그려서 어디서나 같은 모양이 나옵니다."""
    size = 16

    def box(state):
        image = tk.PhotoImage(master=window, width=size + 6, height=size)
        fill = "#ffffff" if state == "off" else ACCENT
        image.put("#a9a6b8" if state == "off" else ACCENT, to=(1, 1, size - 1, size - 1))
        image.put(fill, to=(2, 2, size - 2, size - 2))
        if state == "on":
            for x, y in ((4, 8), (5, 9), (6, 10), (7, 9), (8, 8), (9, 7), (10, 6), (11, 5)):
                image.put("#ffffff", to=(x, y, x + 2, y + 2))
        elif state == "some":
            image.put("#ffffff", to=(4, 7, size - 4, 9))
        return image

    return {state: box(state) for state in ("on", "off", "some")}
