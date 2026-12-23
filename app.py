"""파일 정리 도구 화면. 실행: python3 app.py"""

import os
import shutil
import sys
import tempfile
import time
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

import tidy
from sample import make_sample


def _summarize(problems, limit=10):
    lines = ["· %s: %s" % item for item in problems[:limit]]
    if len(problems) > limit:
        lines.append("… 외 %d개" % (len(problems) - limit))
    return "\n".join(lines)


class App:
    def __init__(self, window):
        self.window = window
        self.plan = None
        self.folder = None
        window.title("파일 정리 도구")
        window.geometry("820x560")
        window.minsize(640, 420)

        frame = ttk.Frame(window, padding=12)
        frame.pack(fill="both", expand=True)

        ttk.Label(frame, text="① 정리할 폴더를 고르세요. 고르기만 해서는 아무것도 옮기지 않습니다.").pack(anchor="w")
        top = ttk.Frame(frame)
        top.pack(fill="x", pady=(6, 4))
        for text, command in (
            ("다운로드 폴더", lambda: self.show(tidy.standard_folder("Downloads"))),
            ("바탕화면", lambda: self.show(tidy.standard_folder("Desktop"))),
            ("다른 폴더…", self.choose),
            ("연습용 폴더", lambda: self.show(make_sample())),
        ):
            ttk.Button(top, text=text, command=command).pack(side="left", padx=(0, 6))

        self.path_text = tk.StringVar()
        ttk.Label(frame, textvariable=self.path_text, wraplength=780).pack(anchor="w")
        ttk.Label(frame, text="② 아래 미리보기를 확인하세요.").pack(anchor="w", pady=(10, 4))

        # 아래쪽 버튼을 먼저 배치해야 창이 작아져도 가려지지 않습니다.
        bottom = ttk.Frame(frame)
        bottom.pack(side="bottom", fill="x", pady=(8, 0))
        self.tidy_button = ttk.Button(bottom, text="③ 정리하기", command=self.run, state="disabled")
        self.tidy_button.pack(side="right")
        self.undo_button = ttk.Button(bottom, text="되돌리기", command=self.undo, state="disabled")
        self.undo_button.pack(side="right", padx=8)
        self.status = tk.StringVar()
        ttk.Label(bottom, textvariable=self.status).pack(side="left")

        ttk.Label(frame, text="파일은 지우지 않고 옮기기만 합니다. 인터넷을 사용하지 않습니다.").pack(side="bottom", anchor="w")

        table = ttk.Frame(frame)
        table.pack(fill="both", expand=True)
        self.tree = ttk.Treeview(table, columns=("to", "why"))
        for column, title, width in (("#0", "파일 이름", 380), ("to", "옮길 폴더", 160), ("why", "이유", 200)):
            self.tree.heading(column, text=title)
            self.tree.column(column, width=width)
        scroll = ttk.Scrollbar(table, command=self.tree.yview)
        self.tree.configure(yscrollcommand=scroll.set)
        self.tree.pack(side="left", fill="both", expand=True)
        scroll.pack(side="right", fill="y")

    def choose(self):
        folder = filedialog.askdirectory()
        if folder:
            self.show(folder)

    def show(self, folder):
        self.folder = Path(folder)
        self.plan = None
        self.tree.delete(*self.tree.get_children())
        self.tidy_button.state(["disabled"])
        self.undo_button.state(["disabled"])
        self.path_text.set(str(self.folder))
        self.status.set("")
        try:
            self.plan = tidy.make_plan(self.folder)
            can_undo = tidy.last_run(self.plan.root) is not None
        except PermissionError:
            messagebox.showerror(
                "접근 권한이 필요합니다",
                "이 폴더를 읽을 수 없습니다.\n맥: 시스템 설정 > 개인정보 보호 및 보안 > 파일 및 폴더에서 허용해 주세요.",
            )
            return
        except (OSError, ValueError) as error:
            messagebox.showerror("열 수 없습니다", str(error))
            return

        for move in self.plan.moves:
            self.tree.insert("", "end", text=move.src.name, values=(self._destination(move), move.reason))
        if self.plan.skipped:
            group = self.tree.insert("", "end", text="건드리지 않는 항목 %d개 (눌러서 보기)" % len(self.plan.skipped))
            for name, reason in self.plan.skipped:
                self.tree.insert(group, "end", text=name, values=("그대로 둠", reason))
        self.status.set("옮길 파일 %d개" % len(self.plan.moves))
        if self.plan.moves:
            self.tidy_button.state(["!disabled"])
        if can_undo:
            self.undo_button.state(["!disabled"])

    @staticmethod
    def _destination(move):
        if move.dst.name == move.src.name:
            return move.folder
        return "%s (새 이름: %s)" % (move.folder, move.dst.name)

    def run(self):
        count = len(self.plan.moves)
        if not messagebox.askyesno(
            "정리할까요?",
            "%s\n\n위 폴더의 파일 %d개를 미리보기대로 옮깁니다.\n나중에 '되돌리기'로 되돌릴 수 있습니다." % (self.plan.root, count),
        ):
            return
        try:
            result = tidy.execute(self.plan)
        except OSError as error:
            messagebox.showerror("정리하지 못했습니다", str(error))
            return
        message = "%d개를 옮겼습니다." % len(result.moved)
        if result.problems:
            message += "\n\n옮기지 못한 파일:\n" + _summarize(result.problems)
        self.show(self.folder)
        messagebox.showinfo("정리 완료", message)

    def undo(self):
        run = tidy.last_run(self.folder)
        if run is None:
            return
        when = time.strftime("%m월 %d일 %H:%M", time.localtime(run["time"]))
        if not messagebox.askyesno("되돌릴까요?", "%s에 정리한 파일 %d개를 원래 자리로 옮깁니다." % (when, len(run["entries"]))):
            return
        try:
            result = tidy.undo(self.folder)
        except OSError as error:
            messagebox.showerror("되돌리지 못했습니다", str(error))
            return
        message = "%d개를 되돌렸습니다.\n(정리할 때 만든 빈 폴더는 지우지 않고 남겨 둡니다.)" % len(result.moved)
        if result.problems:
            message += "\n\n확인할 것:\n" + _summarize(result.problems)
        self.show(self.folder)
        messagebox.showinfo("되돌리기 완료", message)


def selftest():
    """만든 앱이 그 컴퓨터에서 도는지 연습용 폴더로 확인합니다. 성공하면 0."""
    with tempfile.TemporaryDirectory() as state:
        os.environ["FILE_TIDY_HOME"] = state
        window = tk.Tk()
        app = App(window)
        folder = make_sample()
        try:
            app.show(folder)
            window.update()
            moved = len(tidy.execute(app.plan).moved)
            restored = len(tidy.undo(folder).moved)
        finally:
            shutil.rmtree(folder)
            window.destroy()
    return 0 if moved and moved == restored else 1


def main():
    if "--selftest" in sys.argv:
        sys.exit(selftest())
    window = tk.Tk()
    App(window)
    window.mainloop()


if __name__ == "__main__":
    main()
