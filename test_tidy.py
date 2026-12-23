"""임시 폴더에서만 시험합니다. 실제 다운로드 폴더·바탕화면은 건드리지 않습니다."""

import ast
import os
import re
import shutil
import sys
import tempfile
import unicodedata
import unittest
import zipfile
from pathlib import Path
from unittest import mock

import i18n
import macdate
import options
import tidy
import titles
from rules import PACKS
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
            "3월 영수증.pdf": "영수증",
            unicodedata.normalize("NFD", "영수증.pdf"): "영수증",
            "Invoice_2026.pdf": "영수증",
            "역사 과제.hwp": "과제",
            "backup.tar.gz": "압축파일",
            "receipt-setup.exe": "설치파일",  # 설치파일은 이름보다 종류 우선
            "presume.txt": "문서",            # resume의 일부일 뿐
            "이상한파일.xyz": "확인 필요",
            "메모": "확인 필요",
        }
        for name, folder in expected.items():
            self.assertEqual(tidy.classify(name, options.Options(packs=list(PACKS)))[0], folder, name)

    def test_word_folders_are_off_by_default(self):
        self.assertEqual(tidy.classify("역사 과제.hwp")[0], "문서")
        self.assertEqual(tidy.classify("역사 과제.hwp", options.Options(packs=["학생"]))[0], "과제")

    def test_own_word(self):
        chosen = options.Options(words=[["통계학", "수업"]])
        self.assertEqual(tidy.classify("통계학_1.pdf", chosen)[0], "수업")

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
        chosen = options.Options(packs=["학생"])
        tidy.execute(tidy.make_plan(self.root, chosen))
        self.assertTrue((self.root / "Pictures/a.jpg").is_file())
        self.assertTrue((self.root / "Homework/history homework.hwp").is_file())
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
        options.save(path, options.Options(packs=["학생", "없는 묶음"], words=[["a", "../x"], ["b", "c"]]))
        self.assertEqual(options.load(path), options.Options(packs=["학생"], words=[["b", "c"]]))

    def test_suggest_repeated_words(self):
        for name in ["통계학_1.pdf", "통계학_2.pdf", "통계학 정리.docx", "IMG_1.jpg"]:
            self.write(name)
        self.assertEqual(tidy.suggest_words(tidy.make_plan(self.root), options.Options()), [("통계학", 3)])

    def test_suggest_longest_shared_phrase(self):
        for tail in ["aaa1", "bbb2", "ccc3"]:
            self.write("Gemini_Generated_Image_%s.png" % tail)
        found = tidy.suggest_words(tidy.make_plan(self.root), options.Options())
        self.assertEqual(found, [("gemini_generated_image", 3)])

    def test_shorter_phrase_shown_only_when_it_groups_more(self):
        for tail in ["a1", "b2", "c3"]:
            self.write("Gemini_Generated_Image_%s.png" % tail)
        self.write("Gemini_chat.txt")
        found = tidy.suggest_words(tidy.make_plan(self.root), options.Options())
        self.assertEqual(found, [("gemini", 4), ("gemini_generated_image", 3)])

    def test_nested_folders_and_undo(self):
        for tail in ["a1", "b2", "c3"]:
            self.write("Gemini_Generated_Image_%s.png" % tail)
        self.write("Gemini_chat.txt")
        before = snapshot(self.root)
        plan = tidy.make_plan(self.root)
        found = tidy.suggest_words(plan, options.Options())
        nested = tidy.suggest_nested(plan, options.Options(), found)
        self.assertEqual(nested, [("gemini", "gemini", "gemini_generated_image", 3)])
        chosen = options.Options(words=[["gemini", "gemini"], ["gemini_generated_image", "gemini/gemini_generated_image"]])
        self.assertEqual(tidy.execute(tidy.make_plan(self.root, chosen)).problems, [])
        self.assertTrue((self.root / "gemini/gemini_generated_image/Gemini_Generated_Image_a1.png").is_file())
        self.assertTrue((self.root / "gemini/Gemini_chat.txt").is_file())
        tidy.undo(self.root)
        self.assertEqual(snapshot(self.root), before)
        self.assertFalse((self.root / "gemini").exists())

    def test_nested_offered_under_existing_word(self):
        for tail in ["a1", "b2", "c3"]:
            self.write("Gemini_Generated_Image_%s.png" % tail)
        self.write("Gemini_chat.txt")
        chosen = options.Options(words=[["gemini", "채팅"]])
        plan = tidy.make_plan(self.root, chosen)
        nested = tidy.suggest_nested(plan, chosen, tidy.suggest_words(plan, chosen))
        self.assertEqual(nested, [("gemini", "채팅", "gemini_generated_image", 3)])

    def test_folder_depth_limit(self):
        self.assertIsNone(options.folder_path_problem("a/b"))
        for bad in ["a/b/c", "a/..", "/a", "a/"]:
            self.assertIsNotNone(options.folder_path_problem(bad), bad)

    def test_longer_own_word_wins(self):
        chosen = options.Options(words=[["gemini", "채팅"], ["gemini_generated_image", "그림"]])
        self.assertEqual(tidy.classify("Gemini_Generated_Image_a.png", chosen)[0], "그림")
        self.assertEqual(tidy.classify("Gemini_chat.txt", chosen)[0], "채팅")

    def test_title_suggestion_rename_and_undo(self):
        self.write("무제.txt", "# 가을 여행/계획\n본문")
        self.write("회의록.txt", "다른 첫 줄")
        with zipfile.ZipFile(self.root / "다운로드 (3).docx", "w") as archive:
            archive.writestr("word/document.xml", '<w:document xmlns:w="u"><w:p><w:t>연말 보고</w:t></w:p></w:document>')
        self.write("IMG_2.docx", "깨진 파일")
        before = snapshot(self.root)
        chosen = options.Options(titles=True)
        plan = tidy.make_plan(self.root, chosen)
        found = {m.src.name: m.title for m in plan.moves if m.title}
        self.assertEqual(found, {"무제.txt": "가을 여행 계획.txt", "다운로드 (3).docx": "연말 보고.docx"})
        plan.moves = [tidy.with_title(m, chosen) if m.title else m for m in plan.moves]
        tidy.execute(plan)
        self.assertTrue((self.root / "문서/가을 여행 계획.txt").is_file())
        tidy.undo(self.root)
        self.assertEqual(snapshot(self.root), before)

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
