"""화면 모양: 색, 글꼴, 버튼, 체크 표시."""

import subprocess
import math
import sys
import tkinter as tk
from tkinter import font, ttk

PALETTES = {
    "light": dict(ACCENT="#5b4bd6", ACCENT_DARK="#4738b8", TEXT="#1d1d24", MUTED="#6f6d7a", BG="#ffffff",
                  LINE="#e6e4ee", SELECT="#ece9ff", HOVER="#f4f3f8", BORDER="#d5d3e0", OFF="#b6b4c0", AI="#4738b8",
                  PANEL="#f1eeff", PICKED="#d8d1ff"),
    "dark": dict(ACCENT="#6c5ce7", ACCENT_DARK="#5a4bd1", TEXT="#ececf1", MUTED="#9b99a8", BG="#1e1e24",
                 LINE="#34343e", SELECT="#34305a", HOVER="#2a2a33", BORDER="#44444f", OFF="#66646f", AI="#b3a8ff",
                 PANEL="#2a2745", PICKED="#4a4390"),
}
globals().update(PALETTES["light"])


def system_theme():
    """컴퓨터가 어두운 모드면 'dark'."""
    try:
        if sys.platform == "darwin":
            result = subprocess.run(["defaults", "read", "-g", "AppleInterfaceStyle"], capture_output=True, timeout=5)
            return "dark" if b"Dark" in result.stdout else "light"
        if sys.platform == "win32":
            import winreg

            key = r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize"
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key) as handle:
                return "light" if winreg.QueryValueEx(handle, "AppsUseLightTheme")[0] else "dark"
    except (OSError, subprocess.SubprocessError):
        pass
    return "light"


def apply(window, theme="system"):
    """어느 운영체제에서나 색이 같게 나오는 'clam' 모양을 바탕으로 꾸밉니다."""
    globals().update(PALETTES[theme if theme in PALETTES else system_theme()])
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
    style.configure("TButton", padding=(14, 6), background=BG, foreground=TEXT, bordercolor=BORDER, relief="solid")
    style.map("TButton", background=[("active", HOVER)], foreground=[("disabled", OFF)])
    style.configure("Small.TButton", padding=(8, 3), width=0)
    style.configure("Primary.TButton", background=ACCENT, foreground="white", bordercolor=ACCENT,
                    lightcolor=ACCENT, darkcolor=ACCENT, padding=(24, 9), font=(family, size, "bold"))
    style.map("Primary.TButton", background=[("disabled", OFF), ("active", ACCENT_DARK)],
              foreground=[("disabled", BG)], lightcolor=[("disabled", OFF), ("active", ACCENT_DARK)],
              darkcolor=[("disabled", OFF), ("active", ACCENT_DARK)], bordercolor=[("disabled", OFF)])
    style.configure("Accent.TButton", foreground=AI, bordercolor=ACCENT, font=(family, size, "bold"))
    style.configure("On.TButton", padding=(8, 3), width=0, foreground=AI, background=SELECT, bordercolor=ACCENT)
    style.configure("TMenubutton", arrowsize=4, padding=(14, 6), background=BG, foreground=TEXT,
                    arrowcolor=TEXT, bordercolor=BORDER, relief="solid")
    style.map("TMenubutton", background=[("active", HOVER)], foreground=[("disabled", OFF)])
    style.configure("TEntry", fieldbackground=BG, foreground=TEXT, insertcolor=TEXT, bordercolor=BORDER, padding=6)
    style.map("TEntry", bordercolor=[("focus", ACCENT)])
    style.configure("Horizontal.TProgressbar", background=ACCENT, troughcolor=HOVER, bordercolor=LINE,
                    lightcolor=ACCENT, darkcolor=ACCENT)
    style.configure("TScrollbar", background=HOVER, troughcolor=BG, bordercolor=LINE, arrowcolor=MUTED)
    style.map("TScrollbar", background=[("active", SELECT)])
    style.configure("Title.TLabel", font=(family, size + 6 * step, "bold"))
    style.configure("Heading.TLabel", font=(family, size, "bold"))
    style.configure("Muted.TLabel", foreground=MUTED)
    line = font.Font(font=base).metrics("linespace")
    style.configure("Treeview", background=BG, fieldbackground=BG, foreground=TEXT, borderwidth=0, rowheight=line + 10)
    style.map("Treeview", background=[("selected", SELECT)], foreground=[("selected", TEXT)])
    style.layout("Treeview", [("Treeview.treearea", {"sticky": "nswe"})])
    # 분석 후의 '정리 후' 칸은 배경을 깔아 눈에 띄게 합니다.
    style.configure("After.Treeview", background=PANEL, fieldbackground=PANEL, foreground=TEXT, borderwidth=0,
                    rowheight=line + 10)
    style.map("After.Treeview", background=[("selected", PICKED)], foreground=[("selected", TEXT)])
    style.layout("After.Treeview", [("Treeview.treearea", {"sticky": "nswe"})])
    style.configure("AfterTitle.TLabel", background=ACCENT, foreground="white", font=(family, size + step, "bold"))
    style.configure("Hint.TLabel", foreground=AI, font=(family, size, "bold"))
    return (family, size, "bold")


def checkbox_images(window):
    """체크됨·안 됨·일부. 글자(☑) 대신 그려서 어디서나 같은 모양이 나옵니다."""
    size = 16

    def box(state):
        image = tk.PhotoImage(master=window, width=size + 6, height=size)
        fill = BG if state == "off" else ACCENT
        image.put("#a9a6b8" if state == "off" else ACCENT, to=(1, 1, size - 1, size - 1))
        image.put(fill, to=(2, 2, size - 2, size - 2))
        if state == "on":
            for x, y in ((4, 8), (5, 9), (6, 10), (7, 9), (8, 8), (9, 7), (10, 6), (11, 5)):
                image.put("#ffffff", to=(x, y, x + 2, y + 2))
        elif state == "some":
            image.put("#ffffff", to=(4, 7, size - 4, 9))
        return image

    return {state: box(state) for state in ("on", "off", "some")}


def flag_images(window):
    """언어 버튼의 국기. 윈도우는 국기 글자(이모지)를 못 보여 줘서 직접 그립니다."""
    width, height = 24, 16

    def image(color):
        picture = tk.PhotoImage(master=window, width=width, height=height)
        for y in range(height):
            for x in range(width):
                edge = x in (0, width - 1) or y in (0, height - 1)
                picture.put("#a9a6b8" if edge else color(x, y), to=(x, y))
        return picture

    def korea(x, y):
        dx, dy = x + 0.5 - width / 2, y + 0.5 - height / 2
        if dx * dx + dy * dy <= 25:
            return "#cd2e3a" if dy < -2 * math.sin(dx * math.pi / 5) else "#0047a0"
        corner = (2 <= x <= 5 or 18 <= x <= 21) and (y in (2, 4) or y in (11, 13))
        return "#222222" if corner else "#ffffff"

    def usa(x, y):
        if x < 12 and y < 9:
            return "#ffffff" if x % 3 == 2 and y % 3 == 2 else "#3c3b6e"
        return "#b22234" if (y * 13 // height) % 2 == 0 else "#ffffff"

    return {"ko": image(korea), "en": image(usa)}
