"""파일 정리 도구 화면. 실행: python3 app.py"""

import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import tkinter as tk
from dataclasses import replace
from pathlib import Path
from tkinter import filedialog, messagebox, simpledialog, ttk

import ai
import i18n
import options
import tidy
import ui
from i18n import tr
from rules import PACKS
from sample import fill_sample, is_practice, make_sample, practice_folder


class App:
    def __init__(self, window):
        self.window = window
        self.plan = None
        self.folder = None
        self.view = "preview"  # preview | results | settings
        self.excluded = set()  # 옮기지 않을 파일 이름
        self.kept = set()      # 제목 제안을 거절하고 원래 이름을 쓸 파일
        self.edited = {}       # 미리보기에서 직접 적은 새 이름
        self.rows = {}         # 미리보기의 줄 → 옮길 파일
        self.folder_rows = {}  # 미리보기의 폴더 줄 → 그 안의 파일 이름
        self.closed = set()    # 접어 둔 폴더
        self.result_rows = {}  # 정리 결과의 줄 → 지금 파일 위치
        self.ai_picks = {}     # 파일 이름 → AI가 고른 폴더
        self.ai_job = None     # 돌고 있는 AI 작업
        self.settings = tidy.state_dir() / "settings.json"
        self.chosen = options.load(self.settings)
        i18n.set_language(self.chosen.lang)
        self.bold = ui.apply(window)
        self.boxes = ui.checkbox_images(window)
        # 작은 화면(1366x768 등)에서는 아래 버튼이 작업 표시줄에 가리지 않게 낮춥니다.
        height = min(720, window.winfo_screenheight() - 110)
        window.geometry("940x%d+40+10" % height)
        window.minsize(820, min(600, height))
        self._build()

    def _build(self):
        window = self.window
        window.title(tr("파일 정리 도구"))
        self.frame = frame = ttk.Frame(window)
        frame.pack(fill="both", expand=True)
        self._build_sidebar(frame)

        main = ttk.Frame(frame)
        main.pack(side="left", fill="both", expand=True)

        header = ttk.Frame(main, padding=(20, 14, 20, 10))
        header.pack(fill="x")
        self.ai_button = ttk.Button(header, text=tr("✨ AI로 더 정리"), style="Accent.TButton", command=self.ask_ai, state="disabled")
        self.ai_button.pack(side="right", anchor="n")
        self.title_text, self.path_text = tk.StringVar(), tk.StringVar()
        ttk.Label(header, textvariable=self.title_text, style="Title.TLabel").pack(anchor="w")
        ttk.Label(header, textvariable=self.path_text, style="Muted.TLabel", wraplength=500).pack(anchor="w")
        tk.Frame(main, height=1, bg=ui.LINE).pack(fill="x")

        # 아래쪽을 먼저 배치해야 창이 작아져도 가려지지 않습니다.
        bottom = ttk.Frame(main, padding=(20, 10, 20, 12))
        bottom.pack(side="bottom", fill="x")
        tk.Frame(main, height=1, bg=ui.LINE).pack(side="bottom", fill="x")
        self.tidy_button = ttk.Button(bottom, text=tr("정리하기"), style="Primary.TButton", command=self.run, state="disabled")
        self.tidy_button.pack(side="right")
        self.undo_button = ttk.Menubutton(bottom, text=tr("↩ 되돌리기"), state="disabled")
        self.undo_menu = tk.Menu(self.undo_button, tearoff=False)
        self.undo_menu.add_command(label=tr("방금 정리 되돌리기"), command=self.undo)
        self.undo_menu.add_command(label=tr("처음으로 되돌리기"), command=self.undo_all)
        self.undo_button.configure(menu=self.undo_menu)
        self.undo_button.pack(side="right", padx=10)
        left = ttk.Frame(bottom)
        left.pack(side="left", fill="x")
        self.status = tk.StringVar()
        ttk.Label(left, textvariable=self.status).pack(anchor="w")
        ttk.Label(left, text=tr("지우지 않고 옮기기만 · 파일 이름은 밖으로 안 나감"), style="Muted.TLabel").pack(anchor="w")

        self.practice_bar = ttk.Frame(main, padding=(20, 8, 20, 0))
        ttk.Label(self.practice_bar, text=tr("연습 파일:"), style="Muted.TLabel").pack(side="left")
        for text, command in (
            (tr("추가"), self.add_practice_file),
            (tr("삭제"), self.delete_practice_file),
            (tr("내용 수정"), self.edit_practice_file),
            (tr("폴더 열기"), self.open_practice_folder),
            (tr("다시 채우기"), self.refill_practice),
            (tr("새로고침"), lambda: self.show(self.folder, keep=True)),
        ):
            ttk.Button(self.practice_bar, text=text, command=command, style="Small.TButton").pack(side="left", padx=(6, 0))

        self.body = ttk.Frame(main, padding=(12, 6, 8, 0))
        self.body.pack(fill="both", expand=True)
        self.pages = {}

        page = self.pages["preview"] = ttk.Frame(self.body)
        self.banner = ttk.Label(page, style="Banner.TLabel", cursor="hand2")
        self.banner.bind("<Button-1>", lambda _: self.set_view("settings"))
        self.hint = ttk.Label(page, style="Muted.TLabel",
                              text=tr("파일을 두 번 누르거나 오른쪽 클릭하면 이름 수정·위치 열기가 나옵니다."))
        self.hint.pack(side="bottom", anchor="w", padx=8, pady=4)
        self.tree = self._table(page, note_width=230)
        self.tree.bind("<ButtonRelease-1>", self.click)

        page = self.pages["results"] = ttk.Frame(self.body)
        top = ttk.Frame(page)
        top.pack(fill="x", padx=8, pady=(4, 6))
        ttk.Button(top, text=tr("미리보기로"), command=lambda: self.set_view("preview")).pack(side="right")
        self.summary = tk.StringVar(value=tr("아직 정리한 것이 없습니다."))
        ttk.Label(top, textvariable=self.summary, wraplength=470).pack(side="left")
        self.results = self._table(page, note_width=260)

        page = self.pages["settings"] = ttk.Frame(self.body, padding=8)
        self._build_options(page)
        self.set_view("preview")
        self._mark_sidebar()

    def _build_sidebar(self, frame):
        side = tk.Frame(frame, bg=ui.SIDE, width=190, padx=10, pady=14)
        side.pack(side="left", fill="y")
        side.pack_propagate(False)

        def item(text, command, bottom=False):
            label = tk.Label(side, text=text, bg=ui.SIDE, fg=ui.TEXT, anchor="w", padx=10, pady=7,
                             cursor="hand2", takefocus=True, highlightthickness=1,
                             highlightbackground=ui.SIDE, highlightcolor=ui.ACCENT)
            label.pack(side="bottom" if bottom else "top", fill="x", pady=1)
            for event in ("<Button-1>", "<Return>", "<space>"):
                label.bind(event, lambda _: command())
            return label

        tk.Label(side, text=tr("정리할 곳"), bg=ui.SIDE, fg=ui.MUTED, anchor="w", padx=10).pack(fill="x", pady=(0, 6))
        self.places = {
            "Downloads": item("⬇  " + tr("다운로드 폴더"), lambda: self.show(tidy.standard_folder("Downloads"))),
            "Desktop": item("🖥  " + tr("바탕화면"), lambda: self.show(tidy.standard_folder("Desktop"))),
            "other": item("📂  " + tr("다른 폴더…"), self.choose),
            "practice": item("🧪  " + tr("연습용 폴더"), lambda: self.show(practice_folder(tidy.state_dir()))),
        }
        item("🌐  " + ("English" if i18n.lang == "ko" else "한국어"),
             lambda: self.window.after_idle(self.switch_language), bottom=True)
        self.settings_item = item("⚙  " + tr("분류 설정"), lambda: self.set_view(
            "preview" if self.view == "settings" else "settings"), bottom=True)

    def _mark_sidebar(self):
        current = None
        if self.folder:
            current = "other"
            if self.folder == practice_folder(tidy.state_dir(), create=False):
                current = "practice"
            for kind in ("Downloads", "Desktop"):
                if self.folder == Path(tidy.standard_folder(kind)):
                    current = kind
        for key, label in list(self.places.items()) + [("settings", self.settings_item)]:
            on = key == current if key != "settings" else self.view == "settings"
            label.configure(bg=ui.ACCENT if on else ui.SIDE, fg="white" if on else ui.TEXT,
                            highlightbackground=ui.ACCENT if on else ui.SIDE)
        titles = {"Downloads": tr("다운로드 폴더"), "Desktop": tr("바탕화면"), "practice": tr("연습용 폴더")}
        if self.view == "settings":
            self.title_text.set(tr("분류 설정"))
        elif self.folder:
            self.title_text.set(titles.get(current, self.folder.name))
        else:
            self.title_text.set(tr("왼쪽에서 정리할 곳을 고르세요"))
            self.path_text.set(tr("고르기만 해서는 아무것도 옮기지 않습니다."))

    def set_view(self, view):
        self.view = view
        for name, page in self.pages.items():
            if name == view:
                page.pack(fill="both", expand=True)
            else:
                page.pack_forget()
        if view == "results":
            self.tidy_button.configure(text=tr("정리하기"))
            self.tidy_button.state(["disabled"])
        elif self.plan:
            self._count()
        self._mark_sidebar()

    def _table(self, page, note_width):
        box = ttk.Frame(page)
        box.pack(fill="both", expand=True)
        tree = ttk.Treeview(box, columns=("note",), show="tree", selectmode="browse", height=1)
        tree.column("#0", width=380, minwidth=200)
        tree.column("note", width=note_width, minwidth=80)
        tree.tag_configure("folder", font=self.bold)
        tree.tag_configure("off", foreground=ui.MUTED)
        tree.tag_configure("ai", foreground=ui.ACCENT_DARK)
        scroll = ttk.Scrollbar(box, command=tree.yview)
        tree.configure(yscrollcommand=scroll.set)
        tree.grid(row=0, column=0, sticky="nsew")
        scroll.grid(row=0, column=1, sticky="ns")
        box.rowconfigure(0, weight=1)
        box.columnconfigure(0, weight=1)
        for event in ("<Double-1>", "<Button-3>") + (("<Button-2>", "<Control-Button-1>") if sys.platform == "darwin" else ()):
            tree.bind(event, self.menu)
        return tree

    def _use_settings(self, folder):
        """연습용 폴더의 체크와 내 단어는 실제 폴더의 설정과 따로 저장합니다."""
        name = "settings-practice.json" if is_practice(tidy.state_dir(), folder) else "settings.json"
        path = tidy.state_dir() / name
        if path == self.settings:
            return
        self.settings = path
        self.chosen = options.load(path)
        self.chosen.lang = i18n.lang
        self.titles.set(self.chosen.titles)
        for pack, value in self.packs.items():
            value.set(pack in self.chosen.packs)
        self._list_words()
        self.ai_folders.set(self._ai_folder_text())

    def switch_language(self):
        """화면을 다른 언어로 다시 그립니다. 이미 만든 폴더 이름은 바꾸지 않습니다."""
        self.chosen.lang = "en" if i18n.lang == "ko" else "ko"
        i18n.set_language(self.chosen.lang)
        # 언어는 앱 전체 설정이라 항상 기본 설정 파일에 저장합니다.
        main = tidy.state_dir() / "settings.json"
        shared = options.load(main)
        shared.lang = self.chosen.lang
        try:
            options.save(main, shared)
        except OSError:
            pass
        folder, self.folder, self.plan = self.folder, None, None
        self.rows, self.result_rows = {}, {}
        if self.ai_job:
            self.ai_job["stop"], self.ai_job = True, None
        self.ai_picks, self.closed = {}, set()
        self.frame.destroy()
        self._build()
        if folder:
            # 연습용 폴더는 언어마다 따로라서, 그 언어의 것을 엽니다.
            self.show(practice_folder(tidy.state_dir()) if is_practice(tidy.state_dir(), folder) else folder)

    def _save(self):
        try:
            options.save(self.settings, self.chosen)
        except OSError:
            pass  # 저장하지 못해도 이번 실행에는 적용됩니다.

    def _build_options(self, box):
        ttk.Label(box, text=tr("고르지 않으면 파일 종류별로만 나눕니다."), style="Muted.TLabel").pack(anchor="w", pady=(0, 10))
        self.titles = tk.BooleanVar(value=self.chosen.titles)
        ttk.Checkbutton(box, text=tr("뜻 없는 이름에 제목 제안 (txt, md, docx, hwpx)"), variable=self.titles, command=self.changed).pack(anchor="w")

        ttk.Label(box, text=tr("추가로 묶기:")).pack(anchor="w", pady=(14, 2))
        self.packs = {}
        for pack, folders in PACKS.items():
            self.packs[pack] = tk.BooleanVar(value=pack in self.chosen.packs)
            label = "%s (%s)" % (tr(pack), ", ".join(map(tr, folders))) if pack not in folders else tr(pack)
            ttk.Checkbutton(box, text=label, variable=self.packs[pack], command=self.changed).pack(anchor="w", padx=(12, 0))

        ttk.Label(box, text=tr("내 단어")).pack(anchor="w", pady=(14, 2))
        row = ttk.Frame(box)
        row.pack(fill="x")
        self.word, self.word_folder, self.saved_word = tk.StringVar(), tk.StringVar(), tk.StringVar()
        ttk.Label(row, text=tr("이름에")).pack(side="left")
        ttk.Entry(row, textvariable=self.word, width=12).pack(side="left", padx=4)
        ttk.Label(row, text=tr("이 있으면 폴더")).pack(side="left")
        ttk.Entry(row, textvariable=self.word_folder, width=12).pack(side="left", padx=4)
        ttk.Button(row, text=tr("추가"), command=self.add_word).pack(side="left")
        row = ttk.Frame(box)
        row.pack(fill="x", pady=(6, 0))
        self.word_list = ttk.Combobox(row, textvariable=self.saved_word, state="readonly", width=28)
        self.word_list.pack(side="left", padx=(0, 6))
        ttk.Button(row, text=tr("삭제"), command=self.remove_word).pack(side="left")

        ttk.Label(box, text=tr("AI 폴더:")).pack(anchor="w", pady=(14, 2))
        self.ai_folders = tk.StringVar(value=self._ai_folder_text())
        ttk.Entry(box, textvariable=self.ai_folders).pack(fill="x")

        self.groups = ttk.Frame(box)
        self.groups.pack(fill="x", pady=(14, 0))
        ttk.Button(box, text=tr("완료"), style="Primary.TButton", command=lambda: self.set_view("preview")).pack(side="bottom", anchor="e")
        self._list_words()

    def _ai_folder_text(self):
        return ", ".join(self.chosen.ai_folders or ai.DEFAULT_FOLDERS[i18n.lang])

    def ask_ai(self):
        """AI에게 폴더를 물어 미리보기에만 반영합니다. 돌고 있을 때 누르면 멈춥니다."""
        if self.ai_job:
            self.ai_job["stop"] = True
            return
        folders = ai.parse_folders(self.ai_folders.get())
        if not folders:
            messagebox.showerror(tr("AI를 쓸 수 없습니다"), tr("AI 폴더를 쉼표로 나눠 적어 주세요."))
            return
        if ai.runtime_path() is None:
            messagebox.showerror(tr("AI를 쓸 수 없습니다"), tr("이 앱에 AI 실행기가 들어 있지 않습니다."))
            return
        download = not ai.has_model()
        if download and not messagebox.askyesno(
            tr("AI 모델 내려받기"),
            tr("처음 한 번 AI 모델(약 %s)을 인터넷에서 내려받습니다. 계속할까요?") % ai.MODEL_SIZE,
        ):
            return
        self.chosen.ai_folders = [] if folders == ai.DEFAULT_FOLDERS[i18n.lang] else folders
        self._save()
        self.set_view("preview")
        names = [m.src.name for m in tidy.ai_candidates(self.plan)]
        job = self.ai_job = {
            "stop": False, "done": False, "error": "", "status": tr("AI 준비 중…"),
            "picks": {}, "folder": self.folder,
        }
        self.ai_button.configure(text=tr("AI 멈추기"))
        self.tidy_button.state(["disabled"])
        # 화면이 멈추지 않게 따로 돌립니다. 이 안에서는 화면을 건드리지 않습니다.
        threading.Thread(target=self._ai_work, args=(job, names, folders, i18n.lang, download), daemon=True).start()
        self._ai_poll(job)

    @staticmethod
    def _ai_work(job, names, folders, lang, download):
        try:
            if download:
                text = tr("AI 모델 내려받는 중 %d%%")
                ai.download(lambda percent: job.update(status=text % percent), lambda: job["stop"])
            if job["stop"] or not names:
                return
            job["status"] = tr("AI 준비 중…")
            with ai.Server(lambda: job["stop"]) as server:
                for number, name in enumerate(names, 1):
                    if job["stop"]:
                        break
                    job["status"] = tr("AI가 보는 중 %d/%d") % (number, len(names))
                    folder = server.choose(name, folders, lang)
                    if folder:
                        job["picks"][name] = folder
        except ai.AIError as error:
            job["error"] = str(error)
        finally:
            job["done"] = True

    def _ai_poll(self, job):
        if job is not self.ai_job:
            return
        if job["folder"] != self.folder:
            job["stop"] = True
        if not job["done"]:
            self.status.set(job["status"])
            self.tidy_button.state(["disabled"])
            self.window.after(200, self._ai_poll, job)
            return
        self.ai_job = None
        self.ai_button.configure(text=tr("✨ AI로 더 정리"))
        if job["folder"] != self.folder:
            if self.plan:
                self._count()
                self.ai_button.state(["!disabled"])
            return
        self.ai_picks.update(job["picks"])
        self.show(self.folder, keep=True)
        self.status.set(tr("AI 제안 %d개. 미리보기에서 확인하세요.") % len(job["picks"]))
        if job["error"]:
            messagebox.showerror(tr("AI를 쓸 수 없습니다"), job["error"][:300])

    def _list_words(self):
        self.word_list["values"] = ["%s → %s" % tuple(pair) for pair in self.chosen.words]
        self.saved_word.set("")

    def changed(self):
        self.chosen.titles = self.titles.get()
        self.chosen.packs = [pack for pack, on in self.packs.items() if on.get()]
        self._save()
        if self.folder:
            self.show(self.folder, keep=True)

    def add_word(self, word=None, folder=None):
        word = (word or self.word.get()).strip()
        folder = (folder or self.word_folder.get()).strip() or word
        problem = tr("단어를 적어 주세요.") if not word else options.folder_path_problem(folder)
        if problem:
            messagebox.showerror(tr("추가할 수 없습니다"), problem)
            return
        self.chosen.words = [p for p in self.chosen.words if p[0] != word] + [[word, folder]]
        self.word.set("")
        self.word_folder.set("")
        self._list_words()
        self.changed()

    def toggle_group(self, name, on):
        others = [g for g in self.chosen.grouped if g.casefold() != name.casefold()]
        self.chosen.grouped = others + ([name] if on else [])
        self.changed()

    def remove_word(self):
        index = self.word_list.current()
        if index >= 0:
            del self.chosen.words[index]
            self._list_words()
            self.changed()

    def click(self, event):
        """체크 상자를 누르면 빼거나 넣습니다. 폴더 줄의 상자는 안의 파일 전부."""
        item = self.tree.identify_row(event.y)
        if "image" not in self.tree.identify_element(event.x, event.y):
            return
        if item in self.folder_rows:
            names = self.folder_rows[item]
            if names & self.excluded:
                self.excluded -= names
            else:
                self.excluded |= names
        elif item in self.rows:
            self.excluded ^= {self.rows[item].src.name}
        else:
            return
        self._render()

    def menu(self, event):
        tree = event.widget
        item = tree.identify_row(event.y)
        rows = self.rows if tree is self.tree else self.result_rows
        if item not in rows or "image" in tree.identify_element(event.x, event.y):
            return None
        tree.focus(item)
        tree.selection_set(item)
        menu = tk.Menu(tree, tearoff=False)
        menu.add_command(label=tr("이름 수정"), command=self.edit_name)
        menu.add_command(label=tr("위치 열기"), command=self.open_location)
        if tree is self.tree:
            move = self.rows[item]
            name = move.src.name
            if move.title or name in self.edited:
                text = tr("제안한 이름 쓰기") if name in self.kept else tr("원래 이름 쓰기")
                menu.add_command(label=text, command=lambda: self.toggle_name(name))
        try:
            menu.tk_popup(event.x_root, event.y_root)
        finally:
            menu.grab_release()
        return "break"

    def toggle_name(self, name):
        self.kept ^= {name}
        self._render()

    def _applied(self, move):
        """제목 제안이나 직접 적은 이름을 반영한 이동."""
        name = move.src.name
        new = self.edited.get(name) or move.title
        if not new or name in self.kept:
            return move
        return tidy.with_title(replace(move, title=new), self.chosen)

    def selected_moves(self):
        return [self._applied(m) for m in self.plan.moves if m.src.name not in self.excluded]

    def _note(self, move, shown):
        if move.src.name in self.excluded:
            return tr("그대로 둠")
        notes = []
        if shown.by_ai:
            notes.append(tr("AI 제안"))
        elif shown.by_word or shown.group:
            notes.append(shown.reason)
        if shown.dst.name != move.src.name:
            notes.append("→ " + shown.dst.name)
        return "  ".join(notes)

    def _render(self):
        """옮길 폴더별로 묶어 다시 그립니다. 접은 폴더, 고른 줄, 보던 위치는 유지합니다."""
        tree = self.tree
        focused = self.rows[tree.focus()].src.name if tree.focus() in self.rows else None
        for item, names in self.folder_rows.items():
            folder = tree.item(item, "tags")[1]
            (self.closed.discard if tree.item(item, "open") else self.closed.add)(folder)
        position = tree.yview()[0]
        tree.delete(*tree.get_children())
        self.rows, self.folder_rows = {}, {}
        if not self.plan:
            return
        folders = {}
        for move in self.plan.moves:
            shown = self._applied(move)
            folders.setdefault(shown.folder, []).append((move, shown))
        for folder in sorted(folders, key=str.casefold):
            members = folders[folder]
            names = {move.src.name for move, _ in members}
            on = len(names - self.excluded)
            state = "on" if on == len(names) else "some" if on else "off"
            parent = tree.insert("", "end", text=" " + tr("%s (%d개)") % (folder, len(names)), image=self.boxes[state],
                                 open=folder not in self.closed, tags=("folder", folder))
            self.folder_rows[parent] = names
            for move, shown in members:
                name = move.src.name
                included = name not in self.excluded
                item = tree.insert(parent, "end", text=" " + name, image=self.boxes["on" if included else "off"],
                                   values=(self._note(move, shown),),
                                   tags=("off",) if not included else ("ai",) if shown.by_ai else ())
                self.rows[item] = move
                if name == focused:
                    tree.focus(item)
                    tree.selection_set(item)
        if self.plan.skipped:
            group = tree.insert("", "end", text=tr("건드리지 않는 항목 %d개 (눌러서 보기)") % len(self.plan.skipped), tags=("off",))
            for name, reason in self.plan.skipped:
                tree.insert(group, "end", text=name, values=(reason,), tags=("off",))
        tree.yview_moveto(position)
        self._count()

    def _count(self):
        moves = self.selected_moves()
        count = len(moves)
        self.status.set(tr("파일 %d개를 폴더 %d개로") % (count, len({m.folder for m in moves})))
        self.tidy_button.configure(text=tr("%d개 정리하기") % count if count else tr("정리하기"))
        if self.view == "results":
            self.tidy_button.configure(text=tr("정리하기"))
            count = 0
        self.tidy_button.state(["!disabled" if count and not self.ai_job else "disabled"])

    def _selection(self):
        """(지금 보는 표, 고른 줄). 고른 파일이 없으면 안내하고 None."""
        tree = self.results if self.view == "results" else self.tree
        rows = self.rows if tree is self.tree else self.result_rows
        item = tree.focus()
        if item not in rows:
            messagebox.showinfo(tr("파일 고르기"), tr("먼저 표에서 파일 한 줄을 눌러 주세요."))
            return None
        return tree, item

    def open_location(self):
        picked = self._selection()
        if not picked:
            return
        tree, item = picked
        path = self.rows[item].src if tree is self.tree else self.result_rows[item]
        if not path.exists():
            messagebox.showerror(tr("열 수 없습니다"), tr("파일이 그 자리에 없습니다."))
            return
        try:
            subprocess.Popen(tidy.reveal_command(path))
        except OSError as error:
            messagebox.showerror(tr("열 수 없습니다"), str(error))

    def edit_name(self):
        picked = self._selection()
        if not picked:
            return
        tree, item = picked
        path = self.rows[item].src if tree is self.tree else self.result_rows[item]
        current = self._applied(self.rows[item]).name if tree is self.tree else path.name
        stem = simpledialog.askstring(
            tr("이름 수정"), tr("새 이름 (확장자는 그대로 둡니다)"),
            initialvalue=os.path.splitext(current)[0], parent=self.window,
        )
        if stem is None:
            return
        try:
            if tree is self.tree:
                name = self.rows[item].src.name
                self.edited[name] = tidy.edited_name(name, stem.strip())
                self.kept.discard(name)
                self._render()
                return
            new = tidy.rename(self.folder, path, stem.strip())
        except (OSError, ValueError) as error:
            messagebox.showerror(tr("이름을 고칠 수 없습니다"), str(error))
            return
        self.result_rows[item] = new
        self.results.set(item, "note", "→ %s  %s" % (new.name, tr("직접 수정함")))
        self.show(self.folder, keep=True)
        self.set_view("results")

    def _show_results(self, moved, problems, summary):
        """moved: [(원래 이름, 지금 위치)]. 지금 있는 폴더별로 묶어 보여 줍니다."""
        self.results.delete(*self.results.get_children())
        self.result_rows = {}
        root = Path(self.folder).resolve()
        if problems:
            parent = self.results.insert("", "end", text=tr("확인할 파일"), open=True, tags=("folder",))
            for name, reason in problems:
                self.results.insert(parent, "end", text=name, values=(reason,))
        parents = {}
        for old, path in sorted(moved, key=lambda pair: (pair[1].parent.as_posix(), pair[0])):
            folder = path.parent.relative_to(root).as_posix() if root in path.parents[1:] else path.parent.name
            if folder not in parents:
                parents[folder] = self.results.insert("", "end", text=folder, open=True, tags=("folder",))
            note = "→ %s  %s" % (path.name, tr("이름 바뀜")) if old != path.name else ""
            item = self.results.insert(parents[folder], "end", text=old, values=(note,))
            self.result_rows[item] = path
        self.summary.set(summary)
        self.set_view("results")

    def choose(self):
        folder = filedialog.askdirectory()
        if folder:
            self.show(folder)

    def show(self, folder, keep=False):
        if not keep:
            self.excluded, self.kept, self.edited, self.ai_picks = set(), set(), {}, {}
            if Path(folder) != self.folder:
                self.closed = set()
                self.results.delete(*self.results.get_children())
                self.result_rows = {}
                self.summary.set(tr("아직 정리한 것이 없습니다."))
        self.folder = Path(folder)
        self._use_settings(self.folder)
        if self.folder == practice_folder(tidy.state_dir(), create=False):
            self.practice_bar.pack(fill="x", before=self.body)
        else:
            self.practice_bar.pack_forget()
        for child in self.groups.winfo_children():
            child.destroy()
        self.groups.configure(height=1)  # 묶음이 없으면 자리를 줄입니다.
        self.banner.pack_forget()
        self.plan = None
        if not keep:
            self.folder_rows = {}  # 다른 폴더의 접힘 상태를 옮겨 오지 않습니다.
            self.set_view("preview")
        self.tidy_button.configure(text=tr("정리하기"))
        self.tidy_button.state(["disabled"])
        self.undo_button.state(["disabled"])
        self.ai_button.state(["disabled"])
        self.path_text.set(str(self.folder))
        self.status.set("")
        self._mark_sidebar()
        try:
            self.plan = tidy.make_plan(self.folder, self.chosen)
            tidy.apply_ai(self.plan, self.ai_picks)
            can_undo = tidy.last_run(self.plan.root) is not None
        except PermissionError:
            self._render()
            messagebox.showerror(
                tr("접근 권한이 필요합니다"),
                tr("이 폴더를 읽을 수 없습니다.\n맥: 시스템 설정 > 개인정보 보호 및 보안 > 파일 및 폴더에서 허용해 주세요."),
            )
            return
        except (OSError, ValueError) as error:
            self._render()
            messagebox.showerror(tr("열 수 없습니다"), str(error))
            return

        self._render()
        if self.ai_job or tidy.ai_candidates(self.plan):
            self.ai_button.state(["!disabled"])
        unchecked = [(name, count) for name, count, on in self.plan.groups if not on]
        if unchecked:
            listed = ", ".join(tr("%s (%d개)") % pair for pair in unchecked[:3])
            self.banner.configure(text=tr("이름이 겹치는 파일을 폴더로 묶을 수 있어요: %s  ›") % listed)
            self.banner.pack(fill="x", padx=8, pady=(0, 6), before=self.hint)
        if self.plan.groups:
            ttk.Label(self.groups, text=tr("이름 앞부분이 겹치는 파일 (체크하면 폴더로 묶고 기억합니다)")).pack(anchor="w")
        for name, count, on, outer, outer_on in tidy.group_tree(self.plan.groups):
            text = tr("%s (%d개)") % (name, count)
            if outer:
                if outer_on:
                    hint = tr("'%s' 폴더 안에 생깁니다") if on else tr("체크하면 '%s' 폴더 안에 생깁니다")
                else:
                    hint = tr("'%s'도 체크하면 그 안에 생깁니다")
                text = "└ %s  —  %s" % (text, hint % outer)
            value = tk.BooleanVar(value=on)
            check = ttk.Checkbutton(self.groups, text=text, variable=value,
                                    command=lambda n=name, v=value: self.toggle_group(n, v.get()))
            check.value = value  # 변수가 사라지지 않게 붙잡아 둡니다.
            check.pack(anchor="w", padx=(44 if outer else 18, 0))
        if can_undo:
            self.undo_button.state(["!disabled"])

    def run(self):
        moves = self.selected_moves()
        count = len(moves)
        if not messagebox.askyesno(
            tr("정리할까요?"),
            tr("%s\n\n위 폴더의 파일 %d개를 선택한 대로 옮깁니다.\n나중에 '되돌리기'로 되돌릴 수 있습니다.") % (self.plan.root, count),
        ):
            return
        try:
            result = tidy.execute(tidy.Plan(self.plan.root, moves))
        except OSError as error:
            messagebox.showerror(tr("정리하지 못했습니다"), str(error))
            return
        renamed = sum(1 for src, dst in result.moved if src.name != dst.name)
        summary = tr("%d개를 옮겼습니다. ") % len(result.moved)
        summary += tr("이름이 바뀐 파일 %d개 (위쪽).") % renamed if renamed else tr("이름이 바뀐 파일은 없습니다.")
        if result.problems:
            summary += tr(" 옮기지 못한 파일 %d개.") % len(result.problems)
        self.show(self.folder)
        self._show_results([(src.name, dst) for src, dst in result.moved], result.problems, summary)

    def undo(self):
        run = tidy.last_run(self.folder)
        if run is None:
            return
        when = time.strftime(tr("%m월 %d일 %H:%M"), time.localtime(run["time"]))
        if not messagebox.askyesno(tr("되돌릴까요?"), tr("%s에 정리한 파일 %d개를 원래 자리로 옮깁니다.") % (when, len(run["entries"]))):
            return
        try:
            result = tidy.undo(self.folder)
        except OSError as error:
            messagebox.showerror(tr("되돌리지 못했습니다"), str(error))
            return
        summary = tr("%d개를 되돌렸습니다. 정리할 때 만든 폴더는 비어 있으면 함께 지웁니다.") % len(result.moved)
        self.show(self.folder)
        self._show_results([(src.name, dst) for src, dst in result.moved], result.problems, summary)


    def undo_all(self):
        runs = tidy.runs(self.folder)
        if not runs:
            return
        count = sum(len(run["entries"]) for run in runs)
        if not messagebox.askyesno(
            tr("처음으로 되돌릴까요?"),
            tr("%s\n\n이 폴더에서 한 정리 %d번(파일 %d개)을 모두 되돌립니다.") % (self.folder, len(runs), count),
        ):
            return
        try:
            result = tidy.undo_all(self.folder)
        except OSError as error:
            messagebox.showerror(tr("되돌리지 못했습니다"), str(error))
            return
        summary = tr("%d개를 되돌렸습니다. 정리할 때 만든 폴더는 비어 있으면 함께 지웁니다.") % len(result.moved)
        if result.problems:
            summary += tr(" 확인할 파일 %d개.") % len(result.problems)
        self.show(self.folder)
        self._show_results([(src.name, dst) for src, dst in result.moved], result.problems, summary)


    def add_practice_file(self):
        name = simpledialog.askstring(tr("연습 파일 추가"), tr("파일 이름 (예: 수학_1.pdf)"), parent=self.window)
        if name is None:
            return
        name = name.strip()
        problem = options.folder_name_problem(name, 150, tr("파일 이름"))
        if problem:
            messagebox.showerror(tr("추가할 수 없습니다"), problem)
            return
        try:
            with open(self.folder / name, "x", encoding="utf-8") as handle:
                handle.write(name)
        except FileExistsError:
            messagebox.showerror(tr("추가할 수 없습니다"), tr("같은 이름의 파일이 이미 있습니다."))
            return
        except OSError as error:
            messagebox.showerror(tr("추가할 수 없습니다"), str(error))
            return
        self.show(self.folder, keep=True)

    def _practice_file(self):
        """미리보기에서 고른 연습 파일. 연습용 폴더 바로 아래의 파일만."""
        item = self.tree.focus()
        if self.view != "preview" or item not in self.rows:
            messagebox.showinfo(tr("파일 고르기"), tr("미리보기 표에서 파일 한 줄을 눌러 주세요."))
            return None
        path = self.rows[item].src
        inside = path.parent == practice_folder(tidy.state_dir(), create=False).resolve()
        return path if inside and path.is_file() and not path.is_symlink() else None

    def delete_practice_file(self):
        path = self._practice_file()
        if path and messagebox.askyesno(tr("삭제할까요?"), tr("연습 파일 '%s'을(를) 완전히 삭제합니다.") % path.name):
            try:
                path.unlink()
            except OSError as error:
                messagebox.showerror(tr("삭제하지 못했습니다"), str(error))
            self.show(self.folder, keep=True)

    def edit_practice_file(self):
        path = self._practice_file()
        if not path:
            return
        if path.suffix.lower() not in (".txt", ".md"):
            messagebox.showinfo(tr("내용 수정"), tr("txt와 md 파일만 내용을 고칠 수 있습니다. 고친 뒤 '새로고침'을 누르세요."))
            return
        self._open(path)

    def open_practice_folder(self):
        self._open(self.folder)

    def _open(self, path):
        try:
            tidy.open_path(path)
        except OSError as error:
            messagebox.showerror(tr("열 수 없습니다"), str(error))

    def refill_practice(self):
        fill_sample(self.folder)
        self.show(self.folder, keep=True)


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
    if getattr(sys, "frozen", False):
        program = ai.runtime_path()  # 빌드에 AI 실행기가 들어 있고 켜지는지 확인합니다.
        if program is None or subprocess.run([str(program), "--version"], capture_output=True, timeout=60).returncode:
            return 1
    if sys.platform == "win32" and not WINDOW_ICON.is_file():
        return 1  # 빌드에서 아이콘 파일이 빠졌습니다.
    return 0 if moved and moved == restored else 1


def selftest_ai():
    """만든 앱에 든 AI가 실제로 답하는지 확인합니다. 모델을 내려받습니다. 성공하면 0."""
    ai.download(lambda percent: None)
    with ai.Server() as server:
        picked = server.choose("오사카 항공권.pdf", ai.DEFAULT_FOLDERS["ko"])
    return 0 if picked == "여행" else 1


# 실행 파일로 만든 경우에는 함께 넣은 파일이 임시 폴더(_MEIPASS)에 풀립니다.
WINDOW_ICON = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent)) / "assets" / "icon.ico"


def set_window_icon(window):
    """윈도우는 exe 아이콘과 창 아이콘이 따로라서, 창에도 지정해야 깃털 모양이 안 나옵니다."""
    if sys.platform == "win32":
        try:
            window.iconbitmap(default=str(WINDOW_ICON))  # 확인 창에도 적용됩니다.
        except tk.TclError:
            pass  # 아이콘이 없어도 앱은 동작해야 합니다.


def main():
    if "--selftest-ai" in sys.argv:
        sys.exit(selftest_ai())
    if "--selftest" in sys.argv:
        sys.exit(selftest())
    window = tk.Tk()
    set_window_icon(window)
    App(window)
    window.mainloop()


if __name__ == "__main__":
    main()
