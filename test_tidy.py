"""임시 폴더에서만 시험합니다. 실제 다운로드 폴더·바탕화면은 건드리지 않습니다."""

import ast
import os
import re
import shutil
import sys
import subprocess
import tempfile
import unicodedata
import unittest
import zipfile
from pathlib import Path
from unittest import mock

import i18n
import macdate
import options
import sample
import tidy
import titles
from rules import EXTENSION_RULES, NO_AI_FOLDERS
from sample import SAMPLE_FILES


def snapshot(root):
    """폴더 안 모든 파일의 {상대 경로: 내용}."""
    return {
        str(path.relative_to(root)): path.read_bytes()
        for path in root.rglob("*")
        if path.is_file() and not path.is_symlink()
    }


class TidyTest(unittest.TestCase):
    def setUp(self):
        base = Path(tempfile.mkdtemp()).resolve()
        self.addCleanup(shutil.rmtree, base)
        self.root = base / "샘플"
        self.root.mkdir()
        patcher = mock.patch.dict(os.environ, {"FILE_TIDY_HOME": str(base / "state")})
        patcher.start()
        self.addCleanup(patcher.stop)

    def write(self, name, text=None):
        path = self.root / name
        path.parent.mkdir(exist_ok=True)
        path.write_text(name if text is None else text, encoding="utf-8")
        return path

    def make_files(self):
        for name in SAMPLE_FILES:
            self.write(name)
        self.write("내 폴더/안쪽.txt")

    def test_classify(self):
        expected = {
            "a.JPG": "사진",
            "회의록.docx": "문서",
            "3월 영수증.pdf": "문서",
            "역사 과제.hwp": "문서",
            "backup.tar.gz": "압축파일",
            "receipt-setup.exe": "설치파일",  # 설치파일은 이름보다 종류 우선
            "이상한파일.xyz": "확인 필요",
            "메모": "확인 필요",
        }
        for name, folder in expected.items():
            self.assertEqual(tidy.classify(name)[0], folder, name)

    def test_code_and_other_file_types(self):
        expected = {
            "grade_hw10.py": "코드",
            "hw10_template_ai.ipynb": "코드",
            "main.cpp": "코드",
            "data.parquet": "데이터",
            "logo.psd": "디자인",
            "NotoSans.ttf": "글꼴",
            "part.stl": "도면·3D",
            "Microsoft.Services.Store.winmd": "확인 필요",  # 시스템 파일은 일부러 남겨 둠
        }
        for name, folder in expected.items():
            self.assertEqual(tidy.classify(name)[0], folder, name)

    def test_rule_tables_are_consistent(self):
        seen = {}
        for folder, exts in EXTENSION_RULES.items():
            for ext in exts.split():
                self.assertEqual(ext, ext.lower(), ext)
                self.assertNotIn(ext, seen, "%s 가 %s 와 %s 에 모두 있음" % (ext, seen.get(ext), folder))
                seen[ext] = folder
            self.assertIn(folder, i18n.EN, "영어 이름이 없음: " + folder)
        for folder in NO_AI_FOLDERS:
            self.assertIn(folder, EXTENSION_RULES)

    def test_ai_skips_files_it_cannot_judge(self):
        for name in ["a.ttf", "b.psd", "c.stl", "d.mp3", "e.exe"]:
            self.write(name)
        for name in ["f.py", "g.pdf"]:
            self.write(name)
        names = {m.src.name for m in tidy.ai_candidates(tidy.make_plan(self.root))}
        self.assertEqual(names, {"f.py", "g.pdf"})

    def test_undo_removes_only_empty_folders_it_made(self):
        (self.root / "음악").mkdir()  # 원래 있던 빈 폴더
        for name in ["a.jpg", "b.pdf", "c.mp3"]:
            self.write(name)
        tidy.execute(tidy.make_plan(self.root))
        self.write("사진/.DS_Store")
        self.write("문서/내가 넣은 파일.txt")
        tidy.undo(self.root)
        self.assertFalse((self.root / "사진").exists())
        self.assertTrue((self.root / "음악").is_dir())
        self.assertTrue((self.root / "문서/내가 넣은 파일.txt").is_file())

    def test_rename_after_tidy_can_be_undone(self):
        self.write("a.jpg", "원본")
        tidy.execute(tidy.make_plan(self.root))
        new = tidy.rename(self.root, self.root / "사진/a.jpg", "여행")
        self.assertEqual(new, self.root / "사진/여행.jpg")
        self.assertEqual(len(tidy.undo(self.root).moved), 1)
        self.assertEqual(snapshot(self.root), {"a.jpg": "원본".encode()})

    def test_rename_refuses_bad_or_taken_names(self):
        self.write("a.jpg")
        self.write("b.jpg")
        tidy.execute(tidy.make_plan(self.root))
        for stem in ["b", "../밖", "", "x/y"]:
            with self.assertRaises(ValueError, msg=stem):
                tidy.rename(self.root, self.root / "사진/a.jpg", stem)
        self.assertEqual(sorted(p.name for p in (self.root / "사진").iterdir()), ["a.jpg", "b.jpg"])

    @unittest.skipUnless(sys.platform == "darwin", "맥 전용")
    def test_date_added_survives_tidy_and_undo(self):
        old = (1_700_000_000, 0)
        macdate.put(self.write("a.jpg"), old)
        tidy.execute(tidy.make_plan(self.root))
        self.assertEqual(macdate.get(self.root / "사진/a.jpg"), old)
        tidy.undo(self.root)
        self.assertEqual(macdate.get(self.root / "a.jpg"), old)

    def test_every_screen_text_has_english(self):
        missing = []
        for name in ["app.py", "tidy.py", "options.py"]:
            source = (Path(tidy.__file__).parent / name).read_text("utf-8")
            for node in ast.walk(ast.parse(source)):
                if isinstance(node, ast.Call) and getattr(node.func, "id", "") == "tr" and isinstance(node.args[0], ast.Constant):
                    text = node.args[0].value
                    if text not in i18n.EN:
                        missing.append(text)
                    else:  # %s, %d 자리가 같은 순서여야 합니다.
                        spots = r"%[sd]"
                        self.assertEqual(re.findall(spots, text), re.findall(spots, i18n.EN[text]), text)
        self.assertEqual(missing, [])

    def test_english_folders_and_undo(self):
        i18n.set_language("en")
        self.addCleanup(i18n.set_language, "ko")
        self.write("a.jpg")
        self.write("history homework.hwp")
        before = snapshot(self.root)
        chosen = options.Options()
        tidy.execute(self.nested_plan())
        self.assertTrue((self.root / "Pictures/a.jpg").is_file())
        self.assertTrue((self.root / "Documents/history homework.hwp").is_file())
        tidy.undo(self.root)
        self.assertEqual(snapshot(self.root), before)

    def test_reveal_command(self):
        self.assertEqual(tidy.reveal_command("/a b/c.txt", "darwin"), ["open", "-R", "/a b/c.txt"])

    def test_bad_folder_names_are_refused(self):
        for name in ["", "..", "a/b", "a\\b", "../밖", "CON", ".숨김", "끝점."]:
            self.assertIsNotNone(options.folder_name_problem(name), name)
        self.assertIsNone(options.folder_name_problem("통계학 수업"))

    def test_options_are_saved_and_bad_entries_dropped(self):
        path = tidy.state_dir() / "settings.json"
        options.save(path, options.Options(theme="dark", lang="en"))
        self.assertEqual(options.load(path), options.Options(theme="dark", lang="en"))
        path.write_text('{"packs": ["학생"], "words": [["a", "b"]], "ai": false, "grouped": ["x"], "theme": "?"}', "utf-8")  # 예전 설정 파일
        self.assertEqual(options.load(path), options.Options())

    def gemini(self, *tails):
        return ["Gemini_Generated_Image_%s.png" % t for t in tails]

    def nested_plan(self):
        """이전 버전이 만들 수 있던 두 단계 폴더. 되돌리기는 계속 처리해야 합니다."""
        plan = tidy.make_plan(self.root)
        for move in plan.moves:
            if move.src.name.startswith("Gemini_Generated"):
                move.folder = "Gemini/Gemini_Generated_Image"
            elif move.src.name.startswith("Gemini"):
                move.folder = "Gemini"
        tidy._assign_destinations(plan)
        return plan

    def tidy_twice(self):
        """두 번 정리: 두 번째는 첫 번째가 만든 폴더 안에 새 폴더를 만듭니다."""
        self.write("Gemini_chat.txt")
        self.write("a.jpg")
        tidy.execute(self.nested_plan())
        for name in self.gemini("a1") + ["b.jpg"]:
            self.write(name)
        tidy.execute(self.nested_plan())
        self.assertEqual(len(tidy.runs(self.root)), 2)

    def folders_left(self):
        return sorted(p.relative_to(self.root).as_posix() for p in self.root.rglob("*") if p.is_dir())

    def test_undo_all_restores_and_removes_nested_folders(self):
        (self.root / "내 빈 폴더").mkdir()
        self.tidy_twice()
        self.write("Gemini/.DS_Store")
        result = tidy.undo_all(self.root)
        self.assertEqual((len(result.moved), result.problems), (4, []))
        self.assertEqual(self.folders_left(), ["내 빈 폴더"])
        self.assertEqual(sorted(snapshot(self.root)), sorted(["Gemini_chat.txt", "a.jpg", "b.jpg"] + self.gemini("a1")))
        self.assertEqual(tidy.runs(self.root), [])

    def test_undo_all_keeps_folders_with_other_files_and_existing_folders(self):
        (self.root / "사진").mkdir()
        self.tidy_twice()
        self.write("Gemini/내가 넣은 것.txt")
        tidy.undo_all(self.root)
        self.assertEqual(self.folders_left(), ["Gemini", "사진"])
        self.assertTrue((self.root / "Gemini/내가 넣은 것.txt").is_file())

    def test_undo_all_retry_after_locked_file_cleans_every_folder(self):
        self.tidy_twice()
        real = tidy.move_no_overwrite

        def locked(src, dst):
            if src.name.startswith("Gemini_Generated"):
                raise PermissionError("사용 중")
            real(src, dst)

        with mock.patch("tidy.move_no_overwrite", locked):
            self.assertEqual(len(tidy.undo_all(self.root).problems), 1)
        self.assertEqual(self.folders_left(), ["Gemini", "Gemini/Gemini_Generated_Image"])
        self.assertEqual(len(tidy.undo_all(self.root).moved), 1)
        self.assertEqual(self.folders_left(), [])

    def test_undo_keeps_a_folder_the_user_recreated(self):
        self.write("a.jpg")
        tidy.execute(tidy.make_plan(self.root))
        (self.root / "사진/a.jpg").unlink()
        (self.root / "사진").rename(self.root / "옛 폴더")  # 옛 폴더가 남아 있어 번호가 다시 쓰이지 않음
        (self.root / "사진").mkdir()
        tidy.undo_all(self.root)
        self.assertTrue((self.root / "사진").is_dir())

    def test_never_removes_folders_outside_the_root(self):
        outside = self.root.parent / "밖"
        outside.mkdir()
        tidy._remove_empty(self.root, [(str(outside), None), (str(self.root), None)])
        self.assertTrue(outside.is_dir() and self.root.is_dir())

    def test_reads_hwp_preview_text(self):
        def entry(name, start, size):
            raw = (name + "\0").encode("utf-16-le")
            return raw.ljust(64, b"\0") + len(raw).to_bytes(2, "little") + bytes(50) + \
                start.to_bytes(4, "little") + size.to_bytes(8, "little")

        def table(*values):
            return b"".join(v.to_bytes(4, "little") for v in values).ljust(512, b"\xff")

        text = "주일 예배 순서\r\n<대표기도>".encode("utf-16-le")
        end = 0xFFFFFFFE
        header = bytearray(table()[:512])
        header[:8] = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"
        header[8:76] = bytes(68)
        for offset, value, size in ((30, 9, 2), (32, 6, 2), (44, 1, 4), (48, 1, 4), (56, 4096, 4), (60, 2, 4)):
            header[offset:offset + size] = value.to_bytes(size, "little")
        header[76:80] = bytes(4)  # 0번 칸이 목차표
        body = (table(0xFFFFFFFD, end, end, end)
                + (entry("Root Entry", 3, 512) + entry("PrvText", 0, len(text))).ljust(512, b"\0")
                + table(end) + text.ljust(512, b"\0"))
        path = self.root / "a.hwp"
        path.write_bytes(bytes(header) + body)
        self.assertEqual(titles.text(path), "주일 예배 순서\n대표기도")
        path.write_bytes(b"not a hwp file")
        self.assertEqual(titles.text(path), "")

    def test_reads_many_formats(self):
        import json
        (self.root / "a.ipynb").write_text(json.dumps({"cells": [
            {"cell_type": "markdown", "source": ["# 머신러닝 과제\n", "회귀 분석"]},
            {"cell_type": "code", "source": ["import pandas as pd"]}]}), encoding="utf-8")
        (self.root / "b.html").write_text(
            "<html><head><title>수강신청 안내</title><style>p{}</style></head><body><p>2026 &amp; 1학기</p>"
            "<script>var x=1</script></body></html>", encoding="utf-8")
        (self.root / "c.rtf").write_bytes(rb"{\rtf1\ansi\ansicpg949{\fonttbl{\f0 Malgun;}}\f0 \'b0\'fa\'c1\'a6\par English \u54620?}")
        with zipfile.ZipFile(self.root / "d.odt", "w") as archive:
            archive.writestr("content.xml", '<o:c xmlns:o="o" xmlns:t="t"><t:h>예배 순서</t:h><t:p>찬양</t:p></o:c>')
        with zipfile.ZipFile(self.root / "e.epub", "w") as archive:
            archive.writestr("OEBPS/ch1.xhtml", "<html><body><h1>Chapter One</h1></body></html>")
        (self.root / "f.txt").write_bytes("안녕하세요\n".encode("utf-16"))
        (self.root / "g.py").write_bytes(("# 과제 풀이\n" + "x = '한글'\n" * 1500).encode("utf-8"))
        (self.root / "h.js").write_bytes(("var a='" + "한" * 5000 + "';").encode("utf-8"))  # 한글 중간에서 잘림
        (self.root / "i.txt").write_bytes("한글 문서\n".encode("cp949"))
        (self.root / "j.txt").write_bytes(b"abc\x00\x01binary")
        read = lambda name: titles.text(self.root / name)
        self.assertEqual(read("a.ipynb"), "머신러닝 과제\n회귀 분석\nimport pandas as pd")
        self.assertEqual(read("b.html"), "수강신청 안내\n2026 & 1학기")
        self.assertEqual(read("c.rtf"), "과제\nEnglish 한")
        self.assertEqual(read("d.odt"), "예배 순서\n찬양")
        self.assertEqual(read("e.epub"), "Chapter One")
        self.assertEqual(read("f.txt"), "안녕하세요")
        self.assertTrue(read("g.py").startswith("# 과제 풀이\nx = '한글'"))
        self.assertTrue(read("h.js").startswith("var a='한한"))
        self.assertEqual(read("i.txt"), "한글 문서")
        self.assertEqual(read("j.txt"), "")  # 글자 파일이 아니면 읽지 않습니다.

    def test_old_office_files_with_broken_content_never_raise(self):
        # 맥은 직접 못 읽은 doc·rtf를 textutil에 맡기는데, 깨진 파일에 무엇을 돌려줄지는 맥 버전마다 달라 막아 둡니다.
        nothing = subprocess.CompletedProcess([], 0, b"", b"")
        with mock.patch.object(titles.subprocess, "run", return_value=nothing):
            for name in ("a.doc", "a.xls", "a.ppt", "a.ipynb", "a.epub", "a.odt"):
                (self.root / name).write_bytes(b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1" + os.urandom(2000))
                self.assertEqual(titles.text(self.root / name), "", name)

    def test_reads_document_start_only(self):
        self.write("무제.txt", "# 가을 여행\n\n본문")
        with zipfile.ZipFile(self.root / "a.docx", "w") as archive:
            archive.writestr("word/document.xml", '<w:document xmlns:w="u"><w:p><w:t>연말 보고</w:t></w:p></w:document>')
        self.write("b.docx", "깨진 파일")
        found = {m.src.name: tidy.readable_text(m.src, m.identity) for m in tidy.make_plan(self.root).moves}
        self.assertEqual(found, {"무제.txt": "# 가을 여행\n본문", "a.docx": "연말 보고", "b.docx": ""})

    def test_preview_changes_nothing(self):
        self.make_files()
        before = snapshot(self.root)
        tidy.make_plan(self.root)
        self.assertEqual(snapshot(self.root), before)
        self.assertFalse(tidy.state_dir().exists())

    def test_tidy_then_undo_restores_everything(self):
        self.make_files()
        before = snapshot(self.root)
        plan = tidy.make_plan(self.root)
        result = tidy.execute(plan)
        self.assertEqual(result.problems, [])
        self.assertEqual(len(result.moved), 15)
        self.assertTrue((self.root / "문서" / "통계학_1주차.pdf").is_file())
        self.assertTrue((self.root / "문서" / "3월 영수증.pdf").is_file())
        self.assertTrue((self.root / "확인 필요" / "이상한파일.xyz").is_file())
        # 건드리지 않아야 하는 것들
        for name in ["영화.mp4.crdownload", ".숨김설정", "게임 바로가기.lnk", "내 폴더/안쪽.txt"]:
            self.assertTrue((self.root / name).is_file(), name)
        # 다시 실행해도 만든 폴더는 건드리지 않음
        self.assertEqual(tidy.make_plan(self.root).moves, [])

        undone = tidy.undo(self.root)
        self.assertEqual(undone.problems, [])
        self.assertEqual(snapshot(self.root), before)
        self.assertIsNone(tidy.last_run(self.root))

    def test_never_overwrites(self):
        self.write("사진/a.jpg", "원래 있던 것")
        self.write("a.jpg", "새 것")
        plan = tidy.make_plan(self.root)
        self.assertEqual(plan.moves[0].dst.name, "a (1).jpg")
        self.write("사진/a (1).jpg", "미리보기 뒤에 생긴 것")
        tidy.execute(plan)
        self.assertEqual((self.root / "사진/a.jpg").read_text("utf-8"), "원래 있던 것")
        self.assertEqual((self.root / "사진/a (1).jpg").read_text("utf-8"), "미리보기 뒤에 생긴 것")
        self.assertEqual((self.root / "사진/a (2).jpg").read_text("utf-8"), "새 것")

    def test_move_no_overwrite(self):
        src, dst = self.write("src", "1"), self.write("dst", "2")
        with self.assertRaises(FileExistsError):
            tidy.move_no_overwrite(src, dst)
        self.assertEqual((src.read_text(), dst.read_text()), ("1", "2"))

    def test_disk_without_hard_links(self):
        self.write("a.jpg")
        with mock.patch("os.link", side_effect=OSError("지원 안 함")):
            self.assertEqual(len(tidy.execute(tidy.make_plan(self.root)).moved), 1)

    def test_undo_does_not_overwrite_new_file(self):
        self.write("a.jpg", "처음 것")
        tidy.execute(tidy.make_plan(self.root))
        self.write("a.jpg", "나중 것")
        tidy.undo(self.root)
        self.assertEqual((self.root / "a.jpg").read_text("utf-8"), "나중 것")
        self.assertEqual((self.root / "a (1).jpg").read_text("utf-8"), "처음 것")

    def test_undo_one_run_at_a_time(self):
        self.write("a.jpg")
        tidy.execute(tidy.make_plan(self.root))
        self.write("b.pdf")
        tidy.execute(tidy.make_plan(self.root))
        tidy.undo(self.root)
        self.assertTrue((self.root / "b.pdf").exists())
        self.assertFalse((self.root / "a.jpg").exists())
        tidy.undo(self.root)
        self.assertTrue((self.root / "a.jpg").exists())

    def test_undo_reports_missing_file(self):
        self.write("a.jpg")
        tidy.execute(tidy.make_plan(self.root))
        (self.root / "사진/a.jpg").unlink()
        self.assertEqual(len(tidy.undo(self.root).problems), 1)
        self.assertIsNone(tidy.last_run(self.root))

    def test_undo_can_be_retried(self):
        self.write("a.jpg")
        tidy.execute(tidy.make_plan(self.root))
        with mock.patch("tidy.move_no_overwrite", side_effect=PermissionError("사용 중")):
            self.assertEqual(len(tidy.undo(self.root).problems), 1)
        self.assertEqual(len(tidy.undo(self.root).moved), 1)
        self.assertTrue((self.root / "a.jpg").exists())

    def test_undo_after_crash_during_tidy(self):
        self.write("a.jpg")
        self.write("b.jpg")
        real_move = tidy.move_no_overwrite

        def crash_after_first(src, dst):
            real_move(src, dst)
            raise KeyboardInterrupt  # 옮긴 직후 프로그램이 꺼진 상황

        with mock.patch("tidy.move_no_overwrite", crash_after_first):
            with self.assertRaises(KeyboardInterrupt):
                tidy.execute(tidy.make_plan(self.root))
        self.assertEqual(len(tidy.undo(self.root).moved), 1)
        self.assertEqual(sorted(snapshot(self.root)), ["a.jpg", "b.jpg"])

    def test_changed_or_new_files_after_preview_are_left(self):
        self.write("a.jpg")
        plan = tidy.make_plan(self.root)
        self.write("a.jpg", "내용이 더 늘어남")
        self.write("new.jpg")
        result = tidy.execute(plan)
        self.assertEqual(result.moved, [])
        self.assertTrue((self.root / "a.jpg").exists() and (self.root / "new.jpg").exists())

    def test_partial_download_companion_is_left(self):
        self.write("big.zip", "")
        self.write("big.zip.part")
        self.assertEqual(tidy.make_plan(self.root).moves, [])

    def test_category_name_taken_by_file(self):
        self.write("사진", "폴더가 아닌 파일")
        self.write("a.jpg")
        plan = tidy.make_plan(self.root)
        self.assertNotIn("a.jpg", [move.src.name for move in plan.moves])

    @unittest.skipIf(os.name == "nt", "윈도우는 심볼릭 링크에 관리자 권한이 필요")
    def test_symlinks_are_left(self):
        outside = self.root.parent / "바깥"
        outside.mkdir()
        os.symlink(outside, self.root / "사진")
        os.symlink(outside, self.root / "link.txt")
        self.write("a.jpg")
        self.assertEqual(tidy.make_plan(self.root).moves, [])

    @unittest.skipUnless(sys.platform == "darwin", "맥 전용")
    def test_mac_alias_and_hidden_flag_are_left(self):
        (self.root / "원본 alias").write_bytes(b"book\x00\x00\x00\x00mark" + b"\x00" * 40)
        os.chflags(self.write("hidden.txt"), 0x8000)
        self.assertEqual(tidy.make_plan(self.root).moves, [])

    def test_undo_leaves_replaced_file(self):
        self.write("a.jpg", "원본")
        tidy.execute(tidy.make_plan(self.root))
        (self.root / "사진/a.jpg").rename(self.root.parent / "치워 둔 것.jpg")
        self.write("사진/a.jpg", "전혀 다른 파일")
        result = tidy.undo(self.root)
        self.assertEqual((result.moved, len(result.problems)), ([], 1))
        self.assertEqual((self.root / "사진/a.jpg").read_text("utf-8"), "전혀 다른 파일")

    def test_undo_restores_edited_file(self):
        self.write("a.txt")
        tidy.execute(tidy.make_plan(self.root))
        self.write("문서/a.txt", "옮긴 뒤에 고친 내용")
        self.assertEqual(len(tidy.undo(self.root).moved), 1)

    def test_project_folder_is_refused(self):
        self.write(".git/HEAD")
        self.write("src/main.py")
        for folder in (self.root, self.root / "src"):
            with self.assertRaises(ValueError):
                tidy.make_plan(folder)

    def test_packaged_app_does_not_move_itself(self):
        exe = self.write("FileTidy.exe")
        with mock.patch.object(sys, "frozen", True, create=True), mock.patch.object(sys, "executable", str(exe)):
            self.assertEqual(tidy.make_plan(self.root).moves, [])

    def test_home_folder_is_refused(self):
        with self.assertRaises(ValueError):
            tidy.make_plan(Path.home())


if __name__ == "__main__":
    unittest.main()
