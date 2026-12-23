"""CI의 윈도우에서 앱 화면을 찍습니다. 가짜 연습 파일만 사용합니다. (Pillow 필요)"""

import os
import sys
import tempfile
import tkinter as tk
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ["FILE_TIDY_HOME"] = tempfile.mkdtemp()

from PIL import ImageGrab  # noqa: E402

import app  # noqa: E402
import tidy  # noqa: E402

out, label = Path(sys.argv[1]), sys.argv[2]
out.mkdir(exist_ok=True)
window = tk.Tk()
app.set_window_icon(window)
screen = app.App(window)


def shot(name):
    window.geometry("+0+0")
    window.attributes("-topmost", True)
    window.focus_force()
    for _ in range(20):
        window.update()
        window.after(100)
    ImageGrab.grab().save(out / ("%s-%s.png" % (label, name)))


screen.show(app.practice_folder(tidy.state_dir()))
shot("ko")
screen.switch_language()
screen.show(app.practice_folder(tidy.state_dir()))
shot("en")
window.destroy()
