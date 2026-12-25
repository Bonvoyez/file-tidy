"""파일 정리 도구 화면. 실행: python3 app.py"""

import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import tkinter as tk
import webbrowser
from dataclasses import replace
from pathlib import Path
from tkinter import filedialog, messagebox, simpledialog, ttk

import ai
import i18n
import options
import tidy
import titles
import ui
import update
from i18n import tr
from sample import make_sample


class App:
    def __init__(self, window, auto_ai=True, check_updates=False):
        self.window = window
        self.auto_ai = auto_ai  # 자동 점검에서는 끕니다. 모델을 묻거나 내려받지 않게.
        self.settings = tidy.state_dir() / "settings.json"
        self.chosen = options.load(self.settings)
        i18n.set_language(self.chosen.lang)
        self.folder = None
        self.new_version = None  # GitHub에 더 새 버전이 있으면 그 번호
        self.release = None      # 그 새 버전을 받을 파일 정보
        self.plan = None
        self.view = "preview"    # preview | results | settings
        self.return_view = "preview"
        self.stage = "now"       # 미리보기에서 now: 지금 그대로 | after: 정리하면 이렇게
        self.classified = False  # 분류를 마쳤으면 True. 그 뒤에 전후 전환이 보입니다.
        self.picks = {}          # 파일 이름 → AI가 고른 폴더 (이번 분류 결과)
        self.how = {}            # 파일 이름 → 고른 근거: content | name | word(규칙 단어)
        self.off = set()         # 버튼으로 끈 폴더
        self.unplaced = set()    # 갈 폴더가 모두 꺼져 그대로 두는 파일
        self.second = set()      # 1순위 폴더가 꺼져 2순위로 가는 파일
        self.answers = {}        # 이미 물어본 것 → (주제, 성격, 근거). 같은 것은 다시 묻지 않습니다.
        self.job = None          # 돌고 있는 AI 작업
        self.excluded = set()    # 옮기지 않을 파일 이름
        self.kept = set()        # 새 이름 대신 원래 이름을 쓸 파일
        self.edited = {}         # 미리보기에서 직접 적은 새 이름
        self.rows = {}           # 미리보기의 줄 → 옮길 파일
        self.folder_rows = {}    # 미리보기의 폴더 줄 → 그 안의 파일 이름
        self.opened = set()      # 펼쳐 둔 폴더. 처음에는 모두 접혀 있습니다.
        self.result_rows = {}    # 정리 결과의 줄 → 지금 파일 위치
        # 작은 화면(1366x768 등)에서는 아래 버튼이 작업 표시줄에 가리지 않게 낮춥니다.
        height = min(720, window.winfo_screenheight() - 110)
        window.geometry("940x%d+40+10" % height)
        window.minsize(820, min(600, height))
        self._build()
        if check_updates:
            self._check_updates()

    # ── 새 버전 알림 ────────────────────────────────────────

    def _check_updates(self):
        """화면이 멈추지 않게 뒤에서 확인합니다. tkinter는 이 스레드에서만 만집니다."""
        found = []
        worker = threading.Thread(target=lambda: found.append(update.check()), daemon=True)
        worker.start()

        def wait():
            if worker.is_alive():
                self.window.after(200, wait)
            elif found and found[0]:
                self.release = found[0]
                self.new_version = self.release.version
                self._show_update()

        wait()

    def _show_update(self):
        """첫 화면과 작업 화면 오른쪽 위에 버튼을 띄웁니다."""
        if not self.new_version:
            return
        text = tr("⬆ 새 버전 %s 받기") % self.new_version
        ttk.Button(self.home, text=text, style="On.TButton", command=self._update_now
                   ).place(relx=1.0, x=-16, y=14, anchor="ne")
        self.update_button = ttk.Button(self.header, text=text, style="On.TButton", command=self._update_now)
        self.update_button.pack(side="right", anchor="n", padx=(0, 8), after=self.header.winfo_children()[0])

    def _update_now(self):
        """버튼을 누르면 새 버전을 받아 바로 바꿉니다. 이 앱이 스스로 바꿀 수 없으면 내려받기 페이지를 엽니다."""
        release = self.release
        if release is None or not release.can_try_install:
            webbrowser.open(update.PAGE_URL)
            return
        if self.job:
            messagebox.showinfo(tr("새 버전 받기"), tr("분석이 끝난 뒤에 눌러 주세요."), parent=self.window)
            return
        if not release.can_install:
            try:
                update.details(release)  # 크기와 해시. 여기서 처음으로 GitHub API를 한 번 씁니다.
            except update.UpdateError as error:
                messagebox.showerror(tr("새 버전을 적용하지 못했습니다"),
                                     tr("대신 내려받기 페이지를 열어 드립니다.") + "\n\n" + str(error)[:300], parent=self.window)
                webbrowser.open(update.PAGE_URL)
                return
        size = "%.0fMB" % (release.size / 1e6)
        if not messagebox.askyesno(
            tr("새 버전 받기"),
            tr("새 버전 %s을(를) 받아 바로 적용할까요?\n받는 크기는 약 %s이고, 끝나면 앱이 잠깐 꺼졌다가 다시 켜집니다.\n아직 옮기지 않은 미리보기는 사라집니다.")
            % (release.version, size), parent=self.window,
        ):
            return
        job = {"stop": False, "done": False, "error": "", "percent": 0, "path": None}

        def work():
            try:
                job["path"] = update.download(release, lambda percent: job.update(percent=percent), lambda: job["stop"])
            except update.UpdateError as error:
                job["error"] = str(error)
            finally:
                job["done"] = True

        dialog = tk.Toplevel(self.window)
        dialog.title(tr("새 버전 받기"))
        dialog.transient(self.window)
        dialog.resizable(False, False)
        dialog.protocol("WM_DELETE_WINDOW", lambda: job.update(stop=True))
        body = ttk.Frame(dialog, padding=20)
        body.pack()
        text = tk.StringVar(value=tr("새 버전을 받는 중… %s") % "0%")
        ttk.Label(body, textvariable=text).pack()
        bar = ttk.Progressbar(body, length=320, maximum=100)
        bar.pack(pady=12)
        ttk.Button(body, text=tr("취소"), command=lambda: job.update(stop=True)).pack()
        dialog.grab_set()
        threading.Thread(target=work, daemon=True).start()

        def poll():
            if not job["done"]:
                bar.configure(value=job["percent"])
                text.set(tr("새 버전을 받는 중… %s") % ("%d%%" % job["percent"]))
                self.window.after(100, poll)
                return
            dialog.destroy()
            if job["stop"] or job["path"] is None and not job["error"]:
                return
            try:
                if job["error"]:
                    raise update.UpdateError(job["error"])
                update.apply(job["path"])
            except update.UpdateError as error:
                messagebox.showerror(tr("새 버전을 적용하지 못했습니다"),
                                     tr("대신 내려받기 페이지를 열어 드립니다.") + "\n\n" + str(error)[:300], parent=self.window)
                webbrowser.open(update.PAGE_URL)
                return
            self.window.destroy()  # 이 앱이 꺼지면 따로 시작한 일이 파일을 바꾸고 다시 켭니다.

        poll()

    # ── 화면 만들기 ─────────────────────────────────────────

    def _build(self):
        window = self.window
        self.bold = ui.apply(window, self.chosen.theme)
        self.boxes = ui.checkbox_images(window)
        self.flags = ui.flag_images(window)
        window.title("FileSsok")
        self.frame = frame = ttk.Frame(window)
        frame.pack(fill="both", expand=True)
        self._build_home(frame)
        self.main = main = ttk.Frame(frame)

        header = self.header = ttk.Frame(main, padding=(20, 14, 20, 10))
        header.pack(fill="x")
        self.settings_button = ttk.Button(header, text=tr("⚙ 설정"), command=self.open_settings)
        self.settings_button.pack(side="right", anchor="n")
        self.back_button = ttk.Button(header, text=tr("← 처음으로"), command=self.go_back)
        self.back_button.pack(side="left", anchor="n", padx=(0, 14))
        self.title_text, self.path_text = tk.StringVar(), tk.StringVar()
        ttk.Label(header, textvariable=self.title_text, style="Title.TLabel").pack(anchor="w")
        ttk.Label(header, textvariable=self.path_text, style="Muted.TLabel", wraplength=500).pack(anchor="w")
        tk.Frame(main, height=1, bg=ui.LINE).pack(fill="x")

        # 아래쪽을 먼저 배치해야 창이 작아져도 가려지지 않습니다.
        self.bottom = bottom = ttk.Frame(main, padding=(20, 10, 20, 12))
        bottom.pack(side="bottom", fill="x")
        self.bottom_line = tk.Frame(main, height=1, bg=ui.LINE)
        self.bottom_line.pack(side="bottom", fill="x")
        self.tidy_button = ttk.Button(bottom, text=tr("분석하기"), style="Primary.TButton", command=self.primary,
                                      state="disabled")
        self.tidy_button.pack(side="right")
        self.undo_button = ttk.Menubutton(bottom, text=tr("↩ 되돌리기"), state="disabled")
        self.undo_menu = tk.Menu(self.undo_button, tearoff=False)
        self.undo_menu.add_command(label=tr("방금 정리 되돌리기"), command=self.undo)
        self.undo_menu.add_command(label=tr("처음으로 되돌리기"), command=self.undo_all)
        self.undo_button.configure(menu=self.undo_menu)
        self.undo_button.pack(side="right", padx=10)
        self.status = tk.StringVar()
        ttk.Label(bottom, textvariable=self.status).pack(side="left")

        self.body = ttk.Frame(main, padding=(12, 6, 8, 0))
        self.body.pack(fill="both", expand=True)
        self.pages = {}
        self._build_preview()
        self._build_results()
        self._build_settings()
        self._build_progress()
        self.set_view("preview")
        self._show_update()

    def _build_home(self, frame):
        """처음 화면: 무엇을 하는 앱인지, 폴더 고르기, 언어."""
        self.home = ttk.Frame(frame)
        self.home.pack(fill="both", expand=True)
        box = ttk.Frame(self.home)
        box.place(relx=0.5, rely=0.47, anchor="center")
        try:
            self.logo = tk.PhotoImage(master=self.window, file=str(ASSETS / "logo.png"))
            ttk.Label(box, image=self.logo).pack()
        except tk.TclError:
            pass  # 그림이 없어도 앱은 동작해야 합니다.
        ttk.Label(box, text="FileSsok", style="Title.TLabel").pack(pady=(10, 2))
        ttk.Label(box, text=tr("AI 파일 정리 시스템"), style="Muted.TLabel").pack(pady=(0, 24))
        ttk.Button(box, text=tr("📂  정리할 폴더 고르기"), style="Primary.TButton", command=self.choose).pack()
        ttk.Label(box, text=tr("🔒 완전 로컬 · 강력한 프라이버시"),
                  style="Muted.TLabel").pack(pady=(10, 0))
        languages = ttk.Frame(box)
        languages.pack(pady=(24, 0))
        self._languages(languages)

    def _languages(self, parent):
        self._choices(parent, (("ko", "한국어"), ("en", "English")), i18n.lang, self.set_language, self.flags)

    def _choices(self, parent, values, current, command, images=None):
        """여러 개 중 하나를 고르는 버튼 줄. 고른 것은 강조합니다."""
        for value, text in values:
            button = ttk.Button(parent, text=text, style="Accent.TButton" if value == current else "TButton",
                                command=lambda v=value: self.window.after_idle(command, v))
            if images:
                button.configure(image=images[value], compound="left", text="  " + text)
            button.pack(side="left", padx=(0, 6))

    def _build_preview(self):
        page = self.pages["preview"] = ttk.Frame(self.body)
        self.chips = ttk.Frame(page, padding=(8, 4, 8, 8))  # 폴더 버튼. 분석한 뒤에 보입니다.
        # 분석 전에는 오른쪽 표 하나만, 분석 후에는 왼쪽에 '지금', 오른쪽에 '정리 후'를 나란히 놓습니다.
        split = self.split = ttk.Frame(page)
        split.pack(fill="both", expand=True)
        split.rowconfigure(1, weight=1)
        self.now_box, self.after_box = ttk.Frame(split), ttk.Frame(split)
        self.now_title, self.after_title = (ttk.Label(split, style="Heading.TLabel", padding=(8, 2)) for _ in range(2))
        self.now_title.configure(text=tr("지금"))
        self.after_title.configure(text=tr("✨ 정리 후"), style="AfterTitle.TLabel")
        self.now_tree = self._table(self.now_box, note_width=0, menu=False)
        self.now_tree.configure(columns=())
        self.now_tree.column("#0", width=260, minwidth=150)
        self.now_tree.bind("<<TreeviewSelect>>", self.follow)
        ttk.Label(self.after_box, style="Hint.TLabel",
                  text=tr("💡 파일을 두 번 누르거나 오른쪽 클릭하면 이름 수정·위치 열기")
                  ).pack(side="bottom", anchor="w", padx=8, pady=6)
        self.tree = self._table(self.after_box, note_width=170)
        self.tree.bind("<ButtonRelease-1>", self.click)

    def _build_results(self):
        page = self.pages["results"] = ttk.Frame(self.body)
        self.summary = tk.StringVar(value=tr("아직 정리한 것이 없습니다."))
        ttk.Label(page, textvariable=self.summary, wraplength=700).pack(anchor="w", padx=8, pady=(4, 6))
        self.results = self._table(page, note_width=260)

    def _build_settings(self):
        page = self.pages["settings"] = ttk.Frame(self.body, padding=(12, 8))

        def section(title):
            ttk.Label(page, text=title, style="Heading.TLabel").pack(anchor="w", pady=(10, 6))
            row = ttk.Frame(page)
            row.pack(anchor="w")
            return row

        self._choices(section(tr("화면 색")),
                      (("system", tr("시스템")), ("light", tr("밝게")), ("dark", tr("어둡게"))),
                      self.chosen.theme, self.set_theme)
        self._languages(section(tr("언어")))
        row = section(tr("AI 모델"))
        ttk.Button(row, text=tr("모델 정보"), style="Small.TButton", command=self.show_model).pack(side="left")

        ttk.Label(section(tr("앱 버전")), text="FileSsok " + update.VERSION, style="Muted.TLabel").pack(side="left")

    def _build_progress(self):
        """분류하는 동안 목록을 덮는 진행 화면."""
        self.overlay = ttk.Frame(self.body)
        box = ttk.Frame(self.overlay)
        box.place(relx=0.5, rely=0.42, anchor="center")
        self.progress_text = tk.StringVar()
        ttk.Label(box, textvariable=self.progress_text, style="Heading.TLabel").pack()
        self.progress = ttk.Progressbar(box, length=360, maximum=100)
        self.progress.pack(pady=14)
        ttk.Button(box, text=tr("취소"), command=self.cancel).pack()

    def _table(self, page, note_width, menu=True):
        box = ttk.Frame(page)
        box.pack(fill="both", expand=True)
        tree = ttk.Treeview(box, columns=("note",), show="tree", selectmode="browse", height=1)
        tree.column("#0", width=380, minwidth=200)
        tree.column("note", width=note_width, minwidth=80)
        tree.tag_configure("folder", font=self.bold)
        tree.tag_configure("off", foreground=ui.MUTED)
        tree.tag_configure("ai", foreground=ui.AI)
        scroll = ttk.Scrollbar(box, command=tree.yview)
        tree.configure(yscrollcommand=scroll.set)
        tree.grid(row=0, column=0, sticky="nsew")
        scroll.grid(row=0, column=1, sticky="ns")
        box.rowconfigure(0, weight=1)
        box.columnconfigure(0, weight=1)
        for event in (("<Double-1>", "<Button-3>") + (
                ("<Button-2>", "<Control-Button-1>") if sys.platform == "darwin" else ())) if menu else ():
            tree.bind(event, self.menu)
        return tree

    def _build_folders(self):
        """분석 결과의 폴더마다 버튼 하나. 처음에는 모두 켜져 있습니다."""
        for child in self.chips.winfo_children():
            child.destroy()
        self.chips.pack_forget()
        if not (self.classified and self.plan):
            return
        counts = {}
        for move in self.plan.moves:
            folder = self._place(move)
            if folder:
                counts[folder] = counts.get(folder, 0) + 1
        ttk.Label(self.chips, text=tr("폴더"), style="Heading.TLabel").grid(row=0, column=0, sticky="w", padx=(0, 10))
        names = sorted(counts, key=lambda f: (-counts[f], f)) + sorted(self.off - set(counts))
        for index, name in enumerate(names):
            on = name not in self.off
            ttk.Button(self.chips, text="✓ %s  %d" % (name, counts[name]) if on else name,
                       style="On.TButton" if on else "Small.TButton",
                       command=lambda n=name: self.toggle_folder(n)
                       ).grid(row=index // 5, column=index % 5 + 1, sticky="w", padx=(0, 6), pady=2)
        self.chips.pack(side="top", fill="x", before=self.split)

    def _choices_for(self, move):
        """이 파일이 갈 수 있는 폴더. 앞이 1순위(주제), 그다음이 2순위(문서 성격)."""
        topic, kind, _ = self.answers.get(self._key(move), (None, None, ""))
        return [f for f in (topic, kind) if f] or [tidy.classify(move.src.name)[0]]

    def _place(self, move):
        """켜져 있는 폴더 중 순위가 가장 높은 곳. 없으면 None."""
        return next((f for f in self._choices_for(move) if f not in self.off), None)

    def toggle_folder(self, name):
        """AI의 답은 그대로 쓰고 폴더만 켜고 끕니다. 다시 분석하지 않아 바로 바뀝니다."""
        self.off ^= {name}
        self.stage = "after"
        self.show(self.folder, keep=True)
        self._build_folders()

    # ── 화면 옮겨 다니기 ────────────────────────────────────

    def set_view(self, view):
        self.view = view
        self.back_button.configure(text=tr("← 처음으로") if view == "preview" else tr("← 뒤로"))
        # 설정 화면에는 아래 버튼들이 필요 없습니다.
        if view == "settings":
            self.bottom.pack_forget()
            self.bottom_line.pack_forget()
            self.settings_button.pack_forget()
        else:
            if not self.bottom.winfo_manager():
                self.bottom.pack(side="bottom", fill="x", before=self.body)
                self.bottom_line.pack(side="bottom", fill="x", before=self.body)
            if not self.settings_button.winfo_manager():
                others = [w for w in self.header.pack_slaves() if w is not self.settings_button]
                self.settings_button.pack(side="right", anchor="n", **({"before": others[0]} if others else {}))
        for name, page in self.pages.items():
            if name == view:
                page.pack(fill="both", expand=True)
            else:
                page.pack_forget()
        if view == "settings":
            self.title_text.set(tr("설정"))
        elif self.folder:
            self.title_text.set(self.folder.name)
        if self.plan or view == "results":
            self._count()

    def open_settings(self):
        self.return_view = self.view
        self.set_view("settings")

    def go_back(self):
        if self.view == "settings":
            self.set_view(self.return_view)
        elif self.view == "results":
            self.set_view("preview")
        else:
            self.go_home()

    def go_home(self):
        self._drop_job()
        self.folder, self.plan = None, None
        self.main.pack_forget()
        self.home.pack(fill="both", expand=True)

    def choose(self):
        """정리할 수 없는 폴더를 고르면 이유를 알려 주고 바로 다시 고르게 합니다."""
        while True:
            folder = filedialog.askdirectory()
            if not folder:
                return  # 취소하면 보던 화면 그대로 둡니다.
            try:
                tidy.check_root(folder)
            except (OSError, ValueError) as error:
                messagebox.showerror(tr("열 수 없습니다"), str(error))
                continue
            self.show(folder)
            return

    def _rebuild(self):
        """언어나 색을 바꾼 뒤 화면을 다시 그립니다. 보던 폴더와 분류 결과는 유지합니다."""
        folder, view = self.folder, self.view
        self._drop_job()
        self.rows, self.folder_rows, self.result_rows, self.plan = {}, {}, {}, None
        self.frame.destroy()
        self._build()
        if folder:
            self.show(folder, keep=True)
            self._build_folders()
            if view == "settings":
                self.return_view = "preview"
                self.set_view("settings")

    def _save(self):
        try:
            options.save(self.settings, self.chosen)
        except OSError:
            pass  # 저장하지 못해도 이번 실행에는 적용됩니다.

    def set_language(self, lang):
        """이미 만든 폴더 이름은 바꾸지 않습니다. 분류는 새 언어로 다시 해야 합니다."""
        if lang == i18n.lang:
            return
        self.chosen.lang = lang
        i18n.set_language(lang)
        self._save()
        self._forget_result()
        self.opened = set()
        self._rebuild()

    def set_theme(self, theme):
        if theme == self.chosen.theme:
            return
        self.chosen.theme = theme
        self._save()
        self._rebuild()

    def show_model(self):
        if ai.runtime_path() is None:
            state = tr("이 앱에 AI 실행기가 들어 있지 않습니다.")
        elif ai.has_model():
            state = tr("내려받음 (%s)") % ai.MODEL_SIZE
        else:
            state = tr("처음 분석할 때 내려받습니다 (%s)") % ai.MODEL_SIZE
        messagebox.showinfo(tr("모델 정보"), "\n".join((
            tr("이름: %s") % "Qwen3.5-2B (Q4_K_M)",
            tr("상태: %s") % state,
            tr("실행: llama.cpp, 내 컴퓨터 안에서만"),
            tr("라이선스: Qwen3.5 Apache 2.0, llama.cpp MIT"),
            tr("저장 위치: %s") % ai.model_path().parent,
        )), parent=self.window)

    def _assign(self):
        """켠 폴더에 맞춰 파일마다 갈 곳을 정합니다."""
        self.picks, self.how, self.unplaced, self.second = {}, {}, set(), set()
        if not self.classified:
            return
        candidates = {m.src.name for m in tidy.ai_candidates(self.plan)}
        for move in self.plan.moves:
            name = move.src.name
            folder = self._place(move)
            if folder is None:
                self.unplaced.add(name)
                continue
            choices = self._choices_for(move)
            answer = self.answers.get(self._key(move), (None, None, ""))
            if name in candidates and (answer[0] or answer[1]):
                self.picks[name], self.how[name] = folder, answer[2]
                if folder != choices[0]:
                    self.second.add(name)

    def _forget_result(self):
        self.picks, self.how = {}, {}
        self.off, self.unplaced, self.second = set(), set(), set()
        self.stage, self.classified = "now", False
        if hasattr(self, "chips"):
            self.chips.pack_forget()

    def _key(self, move):
        """AI에게 묻는 내용. 파일, 언어, 내용 보기 설정이 같으면 답도 같습니다."""
        return move.src, move.identity, i18n.lang

    def primary(self):
        """아래 큰 버튼. 지금 상태에서는 분류하고, 분류한 화면에서는 실제로 옮깁니다."""
        if self.stage == "after":
            self.run()
        else:
            self.classify()

    def classify(self):
        if self.job or not self.plan:
            return
        moves = tidy.ai_candidates(self.plan)
        pending = [m for m in moves if self._key(m) not in self.answers]
        if not pending or not self.auto_ai:
            self._finish()
            return
        if ai.runtime_path() is None:
            self._finish(tr("AI 실행기가 없어 파일 종류별로 나눴습니다."))
            return
        download = not ai.has_model()
        if download and not messagebox.askyesno(
            tr("AI 모델 내려받기"),
            tr("AI를 쓰려면 처음 한 번 모델(약 %s)을 내려받아야 합니다. 지금 받을까요?") % ai.MODEL_SIZE
            + tr("\n\n'아니요'를 누르면 이번에는 파일 종류별로 나눕니다."),
        ):
            self._finish(tr("AI 없이 파일 종류별로 나눴습니다."))
            return
        job = self.job = {
            "stop": False, "done": False, "error": "", "status": tr("AI 준비 중…"), "percent": None,
            "answers": {},
        }
        self.tidy_button.state(["disabled"])
        self.undo_button.state(["disabled"])
        self.settings_button.state(["disabled"])
        self.overlay.place(relx=0, rely=0, relwidth=1, relheight=1)
        self.overlay.lift()
        keys = [(m.src.name, self._key(m)) for m in pending]
        # 화면이 멈추지 않게 따로 돌립니다. 이 안에서는 화면을 건드리지 않습니다.
        threading.Thread(target=self._work, args=(job, keys, download), daemon=True).start()
        self._poll(job)

    @staticmethod
    def _work(job, keys, download):
        """모델을 준비하고 파일을 하나씩 묻습니다."""
        try:
            if download:
                text = tr("AI 모델 내려받는 중 %d%%")
                ai.download(lambda percent: job.update(status=text % percent, percent=percent), lambda: job["stop"])
            if job["stop"]:
                return
            job.update(status=tr("AI 준비 중…"), percent=None)
            with ai.Server(lambda: job["stop"]) as server:
                for number, (name, key) in enumerate(keys):
                    if job["stop"]:
                        break
                    job.update(status=tr("AI가 분석 중 %d/%d") % (number + 1, len(keys)),
                               percent=100 * number / len(keys))
                    path, identity, lang = key
                    try:
                        content = tidy.readable_text(path, identity)
                    except Exception:  # 읽을 수 없는 파일 하나 때문에 분석 전체가 멈추지 않게
                        content = ""
                    topic = kind = None
                    # 이름에 뜻이 없고 읽을 내용도 없으면 AI가 판단할 것이 없습니다.
                    if content or not titles.is_meaningless(path.stem):
                        topics = ai.DEFAULT_FOLDERS[lang]
                        topic = (server.choose_topic(name, topics, lang, content)
                                 or ai.named_folder(name, topics, content))
                        kind = server.choose(name, ai.KINDS[lang], lang, content)
                    job["answers"][key] = topic, kind, "content" if content else "name"
        except ai.AIError as error:
            job["error"] = str(error)
        except Exception as error:  # 창 없는 앱은 스레드 오류가 어디에도 안 보이므로 화면에 알립니다.
            job["error"] = "%s: %s" % (type(error).__name__, error)
        finally:
            job["done"] = True

    def _poll(self, job):
        if job is not self.job:
            return
        if not job["done"]:
            if not job["stop"]:
                self.progress_text.set(job["status"])
            if job["percent"] is None:  # 얼마나 걸릴지 모를 때는 왔다 갔다 합니다.
                if str(self.progress.cget("mode")) != "indeterminate":
                    self.progress.configure(mode="indeterminate")
                    self.progress.start(12)
            else:
                self.progress.stop()
                self.progress.configure(mode="determinate", value=job["percent"])
            self.window.after(100, self._poll, job)
            return
        self.answers.update(job["answers"])
        cancelled = job["stop"]
        self._drop_job()
        if cancelled:
            self.show(self.folder, keep=True)
            self.status.set(tr("분석을 취소했습니다."))
            return
        self._finish()
        if job["error"]:
            messagebox.showerror(tr("AI를 쓸 수 없습니다"),
                                 tr("파일 종류별로 나눴습니다.") + "\n\n" + job["error"][:300])

    def cancel(self):
        if self.job:
            self.job["stop"] = True
            self.progress_text.set(tr("취소하는 중…"))

    def _drop_job(self):
        if self.job:
            self.job["stop"], self.job = True, None
        self.progress.stop()
        self.progress.configure(mode="determinate", value=0)
        self.overlay.place_forget()
        self.settings_button.state(["!disabled"])

    def _finish(self, message=""):
        """분석 결과를 모아 '정리 후' 화면을 보여 줍니다. 아직 아무것도 옮기지 않습니다."""
        self.classified, self.stage = True, "after"
        wide = min(1180, self.window.winfo_screenwidth() - 60)
        if self.window.winfo_width() < wide:
            self.window.geometry("%dx%d" % (wide, self.window.winfo_height()))
        self.show(self.folder, keep=True)
        self._build_folders()
        picked = sum(1 for m in self.plan.moves if m.by_ai)
        self.status.set(message or tr("AI가 %d개를 골랐고, %d개는 파일 종류별로 나눴습니다.")
                        % (picked, len(self.plan.moves) - picked))

    # ── 목록 ────────────────────────────────────────────────

    def show(self, folder, keep=False):
        if not keep:
            self._drop_job()
            self._forget_result()
            self.excluded, self.kept, self.edited = set(), set(), {}
            if Path(folder) != self.folder:
                self.opened, self.folder_rows, self.answers = set(), {}, {}
                self.results.delete(*self.results.get_children())
                self.result_rows = {}
                self.summary.set(tr("아직 정리한 것이 없습니다."))
        self.folder = Path(folder)
        self.home.pack_forget()
        self.main.pack(fill="both", expand=True)
        self.plan = None
        if not keep:
            self.set_view("preview")
        self.title_text.set(tr("설정") if self.view == "settings" else self.folder.name)
        self.path_text.set(str(self.folder))
        self.tidy_button.configure(text=tr("분석하기"))
        self.tidy_button.state(["disabled"])
        self.undo_button.state(["disabled"])
        self.status.set("")
        try:
            self.plan = tidy.make_plan(self.folder)
            self._assign()
            tidy.apply_ai(self.plan, self.picks)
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
        if can_undo:
            self.undo_button.state(["!disabled"])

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
            name = self.rows[item].src.name
            if name in self.edited:
                text = tr("새 이름 쓰기") if name in self.kept else tr("원래 이름 쓰기")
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
        """직접 적은 새 이름을 반영한 이동."""
        name = move.src.name
        new = self.edited.get(name)
        if not new or name in self.kept:
            return move
        return tidy.with_name(replace(move), new)

    def selected_moves(self):
        stay = self.excluded | self.unplaced
        return [self._applied(m) for m in self.plan.moves if m.src.name not in stay]

    def _note(self, move, shown):
        if move.src.name in self.excluded:
            return tr("그대로 둠")
        notes = []
        if shown.by_ai:
            read = self.how.get(move.src.name) == "content"
            notes.append(tr("AI · 내용+이름") if read else tr("AI · 이름만 (내용 없음)"))
            if move.src.name in self.second:
                notes.append(tr("2순위"))
        if shown.dst.name != move.src.name:
            notes.append("→ " + shown.dst.name)
        return "  ".join(notes)

    def _render(self):
        """목록을 다시 그립니다. 펼친 폴더, 고른 줄, 보던 위치는 유지합니다."""
        tree = self.tree
        focused = self.rows[tree.focus()].src.name if tree.focus() in self.rows else None
        for item in self.folder_rows:
            if tree.exists(item):
                folder = tree.item(item, "tags")[1]
                (self.opened.add if tree.item(item, "open") else self.opened.discard)(folder)
        position = tree.yview()[0]
        tree.delete(*tree.get_children())
        self.rows, self.folder_rows = {}, {}
        self._layout()
        if not self.plan:
            return
        if self.classified:
            self._render_after(focused)
        else:
            self._render_now(focused)
        tree.yview_moveto(position)
        self._count()

    def _layout(self):
        """분석 전에는 한 칸, 분석 후에는 두 칸."""
        split = self.split
        for part in (self.now_title, self.after_title, self.now_box, self.after_box):
            part.grid_forget()
        self.tree.configure(style="After.Treeview" if self.classified and self.plan else "Treeview")
        self.now_tree.delete(*self.now_tree.get_children())
        if not (self.classified and self.plan):
            split.columnconfigure(0, weight=1, minsize=0)
            split.columnconfigure(1, weight=0, minsize=0)
            self.after_box.grid(row=1, column=0, sticky="nsew")
            return
        split.columnconfigure(0, weight=2, minsize=260)
        split.columnconfigure(1, weight=5, minsize=0)
        self.now_title.grid(row=0, column=0, sticky="w")
        self.after_title.grid(row=0, column=1, sticky="ew")
        self.now_box.grid(row=1, column=0, sticky="nsew", padx=(0, 10))
        self.after_box.grid(row=1, column=1, sticky="nsew")
        for move in self.plan.moves:
            self.now_tree.insert("", "end", iid=move.src.name, text=" " + move.src.name)
        for name, _ in self.plan.skipped:
            self.now_tree.insert("", "end", text=" " + name, tags=("off",))

    def follow(self, _event):
        """왼쪽에서 고른 파일이 오른쪽 어디로 가는지 보여 줍니다."""
        picked = self.now_tree.selection()
        for item, move in self.rows.items():
            if picked and move.src.name == picked[0]:
                self.tree.see(item)
                self.tree.focus(item)
                self.tree.selection_set(item)

    def _render_now(self, focused):
        """지금 폴더에 있는 그대로. 아무것도 나누지 않고 보여 줍니다."""
        for name, reason in self.plan.skipped:
            self.tree.insert("", "end", text=" " + name, values=(reason,), tags=("off",))
        for move in self.plan.moves:
            name = move.src.name
            new = self.edited.get(name) if name not in self.kept else None
            item = self.tree.insert("", "end", text=" " + name, values=("→ " + new if new else "",))
            self.rows[item] = move
            if name == focused:
                self.tree.focus(item)
                self.tree.selection_set(item)

    def _render_after(self, focused):
        """옮길 폴더별로 묶어 보여 줍니다."""
        tree = self.tree
        folders = {}
        for move in self.plan.moves:
            if move.src.name in self.unplaced:
                continue
            shown = self._applied(move)
            folders.setdefault(shown.folder, []).append((move, shown))
        for folder in sorted(folders, key=str.casefold):
            members = folders[folder]
            names = {move.src.name for move, _ in members}
            on = len(names - self.excluded)
            state = "on" if on == len(names) else "some" if on else "off"
            parent = tree.insert("", "end", text=" " + tr("%s (%d개)") % (folder, len(names)),
                                 image=self.boxes[state], open=folder in self.opened, tags=("folder", folder))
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
        if self.unplaced:
            stay = tree.insert("", "end", open=True, tags=("off",),
                               text=tr("옮기지 않고 그대로 두는 파일 %d개") % len(self.unplaced))
            for move in self.plan.moves:
                if move.src.name in self.unplaced:
                    item = tree.insert(stay, "end", text=" " + move.src.name, tags=("off",))
                    self.rows[item] = move
        if self.plan.skipped:
            group = tree.insert("", "end", tags=("off",),
                                text=tr("건드리지 않는 항목 %d개 (눌러서 보기)") % len(self.plan.skipped))
            for name, reason in self.plan.skipped:
                tree.insert(group, "end", text=name, values=(reason,), tags=("off",))

    def _count(self):
        """아래 상태 글과 큰 버튼을 지금 화면에 맞춥니다."""
        count, text = 0, tr("분석하기")
        if self.plan and self.view != "results":
            if self.stage == "after":
                moves = self.selected_moves()
                count = len(moves)
                text = tr("적용하기 (%d개)") % count if count else tr("적용하기")
                self.status.set(tr("파일 %d개를 폴더 %d개로") % (count, len({m.folder for m in moves})))
            else:
                count = len(self.plan.moves)
                self.status.set(tr("지금 상태: 옮길 수 있는 파일 %d개") % count)
        self.tidy_button.configure(text=text)
        self.tidy_button.state(["!disabled" if count and not self.job else "disabled"])

    # ── 파일 다루기 ─────────────────────────────────────────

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

    def run(self):
        moves = self.selected_moves()
        count = len(moves)
        if not messagebox.askyesno(
            tr("적용할까요?"),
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
        if not messagebox.askyesno(tr("되돌릴까요?"),
                                   tr("%s에 정리한 파일 %d개를 원래 자리로 옮깁니다.") % (when, len(run["entries"]))):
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


def selftest():
    """만든 앱이 그 컴퓨터에서 도는지 임시 폴더로 확인합니다. 성공하면 0."""
    with tempfile.TemporaryDirectory() as state:
        os.environ["FILE_TIDY_HOME"] = state
        window = tk.Tk()
        app = App(window, auto_ai=False)
        folder = make_sample()
        try:
            app.show(folder)
            app.classify()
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
ASSETS = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent)) / "assets"
WINDOW_ICON = ASSETS / "icon.ico"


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
    App(window, check_updates=True)
    window.mainloop()


if __name__ == "__main__":
    main()
