"""임시 폴더에서만 시험합니다. 실제 다운로드 폴더·바탕화면은 건드리지 않습니다."""

import os
import shutil
import sys
import tempfile
import unicodedata
import unittest
from pathlib import Path
from unittest import mock

import tidy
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
            self.assertEqual(tidy.classify(name)[0], folder, name)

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
        self.assertEqual(len(result.moved), 11)
        self.assertTrue((self.root / "영수증" / "3월 영수증.pdf").is_file())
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
