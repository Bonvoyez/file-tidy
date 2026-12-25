import hashlib
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
import urllib.error
from pathlib import Path
from unittest import mock

import ai
import options
import tidy
import update


class AITest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve() / "files"
        self.root.mkdir()
        env = mock.patch.dict("os.environ", {"FILE_TIDY_HOME": str(self.root.parent / "state")})
        env.start()
        self.addCleanup(env.stop)

    def make(self, *names):
        for name in names:
            (self.root / name).write_text(name, "utf-8")

    def test_ai_changes_preview_only_and_can_be_undone(self):
        self.make("통계 강의.pdf")
        plan = tidy.make_plan(self.root)
        tidy.apply_ai(plan, {"통계 강의.pdf": "학업"})
        self.assertTrue((self.root / "통계 강의.pdf").exists())
        self.assertEqual(plan.moves[0].dst, self.root / "학업" / "통계 강의.pdf")
        tidy.execute(plan)
        tidy.undo(self.root)
        self.assertEqual([p.name for p in self.root.iterdir()], ["통계 강의.pdf"])

    def test_two_level_folder_can_be_undone(self):
        self.make("과제.pdf")
        plan = tidy.make_plan(self.root)
        tidy.apply_ai(plan, {"과제.pdf": "학교/과제"})
        tidy.execute(plan)
        self.assertTrue((self.root / "학교/과제/과제.pdf").is_file())
        tidy.undo(self.root)
        self.assertEqual([p.name for p in self.root.iterdir()], ["과제.pdf"])

    def test_ai_cannot_leave_the_folder(self):
        self.make("a note.pdf")
        for folder in ("..", "../out", "a/..", "/tmp", ""):
            plan = tidy.make_plan(self.root)
            tidy.apply_ai(plan, {"a note.pdf": folder})
            self.assertEqual(plan.moves[0].folder, "문서", folder)

    def test_choose_accepts_only_listed_folders(self):
        server = ai.Server()
        for content, want in (('{"folder": "학업"}', "학업"), ('{"folder": "-"}', None),
                              ('{"folder": "../x"}', None), ("not json", None)):
            reply = {"choices": [{"message": {"content": content}}]}
            with mock.patch.object(server, "_request", return_value=reply) as request:
                self.assertEqual(server.choose("f.pdf", ["학업"]), want, content)
            body = request.call_args.args[1]
            schema = body["response_format"]["json_schema"]["schema"]
            self.assertEqual(schema["properties"]["folder"]["enum"], ["학업", "-"])
            self.assertEqual(body["messages"][-1]["content"], "파일 이름: f.pdf")

    def test_content_is_sent_with_the_name(self):
        server = ai.Server()
        reply = {"choices": [{"message": {"content": '{"folder": "여행"}'}}]}
        with mock.patch.object(server, "_request", return_value=reply) as request:
            self.assertEqual(server.choose("무제.txt", ["여행"], "ko", "제주도 일정"), "여행")
        self.assertEqual(request.call_args.args[1]["messages"][-1]["content"], "내용:\n제주도 일정\n파일 이름: 무제.txt")

    def test_asks_again_between_two_when_answers_differ(self):
        server = ai.Server()
        with mock.patch.object(server, "choose", side_effect=["학교", "교회", "교회"]) as choose:
            self.assertEqual(server.choose_topic("a.hwp", ["학교", "교회"], "ko", "본문"), "교회")
        self.assertEqual(choose.call_args.args[1], ["학교", "교회"])
        for answers, want in ((["학교", "학교"], "학교"), (["학교", None], "학교"), ([None], None)):
            with mock.patch.object(server, "choose", side_effect=answers):
                self.assertEqual(server.choose_topic("a.hwp", ["학교", "교회"], "ko", "본문"), want)

    def test_kind_question_offers_only_kinds(self):
        messages = ai._messages("a.pdf", ai.KINDS["ko"], "ko", "본문")
        answers = {m["content"] for m in messages if m["role"] == "assistant"}
        self.assertIn('{"folder": "증명서"}', answers)
        self.assertNotIn('{"folder": "학교"}', answers)

    def test_folder_name_in_contents_when_ai_is_unsure(self):
        folders = ["학교", "교회"]
        self.assertEqual(ai.named_folder("기획안.hwp", folders, "교회 앞마당에서"), "교회")
        self.assertIsNone(ai.named_folder("기획안.hwp", folders, "학교와 교회"))

    def test_question_puts_contents_before_name(self):
        question = ai._messages("a.pdf", ["학교"], "ko", "본문")[-1]["content"]
        self.assertLess(question.index("본문"), question.index("a.pdf"))

    def test_installers_and_media_are_not_asked(self):
        self.make("a.pdf", "b.exe", "c.mp3", "d.mp4")
        plan = tidy.make_plan(self.root)
        self.assertEqual([m.src.name for m in tidy.ai_candidates(plan)], ["a.pdf"])

    def fake_model(self, data, served):
        response = mock.MagicMock(status=200)
        response.__enter__.return_value = response
        response.read.side_effect = [served, b""]
        return mock.patch.multiple(ai, MODEL_BYTES=len(data), MODEL_SHA256=hashlib.sha256(data).hexdigest()), \
            mock.patch("urllib.request.urlopen", return_value=response)

    def test_download_keeps_only_the_expected_file(self):
        constants, network = self.fake_model(b"model", b"evil!")
        with constants, network:
            with self.assertRaises(ai.AIError):
                ai.download(lambda _: None)
            self.assertFalse(ai.has_model())
        constants, network = self.fake_model(b"model", b"model")
        with constants, network:
            ai.download(lambda _: None)
            self.assertTrue(ai.has_model())

    def test_missing_runtime_is_an_error(self):
        with mock.patch.dict("os.environ", {"FILE_TIDY_LLM": str(self.root)}):
            self.assertIsNone(ai.runtime_path())
            with self.assertRaises(ai.AIError):
                ai.Server().__enter__()


class UpdateTest(unittest.TestCase):
    def test_reports_only_a_newer_release(self):
        for tag, want in (("v99.0.0", "99.0.0"), ("v" + update.VERSION, None), ("v0.9.0", None), ("nightly", None)):
            with mock.patch.object(update, "_latest_tag", return_value=tag):
                self.assertEqual(update.newer_version(), want, tag)

    def test_stays_quiet_without_internet(self):
        with mock.patch.object(update, "_latest_tag", side_effect=OSError):
            self.assertIsNone(update.newer_version())

    def test_latest_tag_is_read_from_the_page_redirect_not_the_api(self):
        error = urllib.error.HTTPError(update.PAGE_URL, 302, "Found", {"Location": "https://github.com/x/y/releases/tag/v7.8.9"}, None)
        with mock.patch("urllib.request.OpenerDirector.open", side_effect=error):
            self.assertEqual(update._latest_tag(), "v7.8.9")
        error = urllib.error.HTTPError(update.PAGE_URL, 404, "Not Found", {}, None)
        with mock.patch("urllib.request.OpenerDirector.open", side_effect=error):
            with self.assertRaises(OSError):
                update._latest_tag()


class SelfUpdateTest(unittest.TestCase):
    DATA = b"new app bytes" * 1000

    def release(self, **changes):
        base = dict(version="9.9.9", name="FileSsok-windows.exe", url="https://example.test/a.exe",
                    size=len(self.DATA), sha256=hashlib.sha256(self.DATA).hexdigest())
        return update.Release(**{**base, **changes})

    def setUp(self):
        self.home = tempfile.mkdtemp()
        patcher = mock.patch.dict("os.environ", {"FILE_TIDY_HOME": self.home})
        patcher.start()
        self.addCleanup(patcher.stop)
        self.addCleanup(shutil.rmtree, self.home, True)
        installable = mock.patch.object(update, "install_target", return_value=Path(self.home) / "FileSsok.exe")
        installable.start()
        self.addCleanup(installable.stop)

    def test_picks_the_file_for_this_computer(self):
        self.assertEqual(update.asset_name("win32"), "FileSsok-windows.exe")
        self.assertEqual(update.asset_name("darwin", "arm64"), "FileSsok-mac-apple-silicon.zip")
        self.assertEqual(update.asset_name("darwin", "x86_64"), "FileSsok-mac-intel.zip")
        self.assertIsNone(update.asset_name("linux"))

    def test_check_needs_no_api_and_details_reads_the_hash_later(self):
        with mock.patch.object(update, "_latest_tag", return_value="v99.0.0"), \
                mock.patch.object(update, "asset_name", return_value="FileSsok-windows.exe"):
            found = update.check()
        self.assertEqual((found.version, found.url, found.size, found.sha256),
                         ("99.0.0", "https://github.com/Bonvoyez/filessok/releases/download/v99.0.0/FileSsok-windows.exe", 0, ""))
        self.assertTrue(found.can_try_install)
        self.assertFalse(found.can_install)  # 해시를 알기 전에는 적용하지 않습니다.
        body = {"assets": [
            {"name": "other.zip", "size": 1, "digest": "sha256:AA"},
            {"name": "FileSsok-windows.exe", "size": 5, "digest": "sha256:ABCDEF"},
        ]}
        with mock.patch("urllib.request.urlopen", return_value=io.BytesIO(json.dumps(body).encode())) as opened:
            update.details(found)
        self.assertIn("/releases/tags/v99.0.0", opened.call_args[0][0].full_url)
        self.assertEqual((found.size, found.sha256), (5, "abcdef"))
        self.assertTrue(found.can_install)

    def test_details_fail_when_the_api_refuses(self):
        found = self.release(size=0, sha256="")
        with mock.patch("urllib.request.urlopen", side_effect=OSError("rate limit")):
            with self.assertRaises(update.UpdateError):
                update.details(found)
        body = {"assets": [{"name": "FileSsok-windows.exe", "size": 5}]}  # 해시가 없는 릴리스
        with mock.patch("urllib.request.urlopen", return_value=io.BytesIO(json.dumps(body).encode())):
            with self.assertRaises(update.UpdateError):
                update.details(found)

    def test_cannot_install_without_a_hash(self):
        self.assertFalse(self.release(sha256="").can_install)  # 확인할 수 없는 파일은 적용하지 않습니다.
        self.assertFalse(self.release(url="").can_install)

    def test_download_checks_size_and_hash(self):
        with mock.patch("urllib.request.urlopen", return_value=io.BytesIO(self.DATA)):
            path = update.download(self.release(), lambda _: None)
        self.assertEqual(path.read_bytes(), self.DATA)
        damaged = b"X" + self.DATA[1:]
        with mock.patch("urllib.request.urlopen", return_value=io.BytesIO(damaged)):
            with self.assertRaises(update.UpdateError):
                update.download(self.release(), lambda _: None)
        self.assertFalse(update.update_dir().exists() and any(update.update_dir().iterdir()))

    def test_download_can_be_cancelled(self):
        with mock.patch("urllib.request.urlopen", return_value=io.BytesIO(self.DATA)):
            self.assertIsNone(update.download(self.release(), lambda _: None, lambda: True))

    def test_windows_script_survives_odd_paths(self):
        script = update.windows_script(r"C:\Users\홍길동\.file-tidy\update\New App.exe", r"C:\100%\내 폴더\FileSsok.exe")
        self.assertIn('move /y "C:\\Users\\홍길동\\.file-tidy\\update\\New App.exe" "C:\\100%%\\내 폴더\\FileSsok.exe"', script)
        self.assertIn('start "" "C:\\100%%\\내 폴더\\FileSsok.exe"', script)

    @unittest.skipUnless(sys.platform == "win32", "윈도우 전용")
    def test_windows_script_waits_for_the_old_app_then_swaps_and_restarts(self):
        # 실행 중이라 잠긴 파일을 바꾸는 것을 실제로 해 봅니다. 3초 뒤 끝나는 프로그램을 '지금 앱'으로 삼습니다.
        folder = Path(self.home) / "내 폴더 test"
        folder.mkdir()
        target, new, marker = folder / "FileSsok.exe", folder / "new.exe", folder / "started.txt"
        shutil.copy(os.path.join(os.environ["SystemRoot"], "System32", "PING.EXE"), target)
        shutil.copy(os.path.join(os.environ["SystemRoot"], "System32", "cmd.exe"), new)
        old = subprocess.Popen([str(target), "-n", "4", "127.0.0.1"], stdout=subprocess.DEVNULL)
        script = folder / "apply.bat"
        script.write_text(update.windows_script(new, target).replace(
            'start "" "%s"' % target, 'echo done> "%s"' % marker), encoding="utf-8", newline="")
        try:
            subprocess.run(["cmd", "/c", str(script)], timeout=30, check=True, capture_output=True)
        finally:
            old.kill()
        self.assertFalse(new.exists())
        self.assertEqual(target.stat().st_size, os.path.getsize(os.path.join(os.environ["SystemRoot"], "System32", "cmd.exe")))
        self.assertTrue(marker.exists())


class RobustnessTest(unittest.TestCase):
    def test_unreadable_documents_never_stop_the_analysis(self):
        import titles
        for error in (IndexError("x"), OverflowError("x"), AttributeError("x"), MemoryError()):
            with mock.patch.object(titles, "_paragraphs", side_effect=error), \
                    mock.patch.object(titles, "readable", return_value=True):
                self.assertEqual(titles.text(Path("a.docx")), "")

    @unittest.skipUnless(sys.platform == "win32", "윈도우 전용")
    def test_ai_server_dies_with_the_app_even_if_the_app_is_killed(self):
        helper = (
            "import subprocess, sys, time; sys.path.insert(0, %r); import ai\n"
            "child = subprocess.Popen(['ping', '-n', '120', '127.0.0.1'], stdout=subprocess.DEVNULL)\n"
            "ai._die_with_parent(child)\n"
            "print(child.pid, flush=True); time.sleep(120)\n" % os.path.dirname(os.path.abspath(ai.__file__))
        )
        parent = subprocess.Popen([sys.executable, "-c", helper], stdout=subprocess.PIPE, text=True)
        self.addCleanup(parent.stdout.close)
        self.addCleanup(parent.kill)
        child_pid = int(parent.stdout.readline())

        def alive():
            out = subprocess.run(["tasklist", "/fi", "PID eq %d" % child_pid, "/nh"], capture_output=True, text=True).stdout
            return str(child_pid) in out

        self.assertTrue(alive())
        subprocess.run(["taskkill", "/f", "/pid", str(parent.pid)], capture_output=True)  # 작업 관리자로 끝내는 것과 같습니다.
        for _ in range(50):
            if not alive():
                break
            time.sleep(0.1)
        if alive():
            subprocess.run(["taskkill", "/f", "/pid", str(child_pid)], capture_output=True)
        self.assertFalse(alive())


@unittest.skipUnless(sys.platform == "win32", "윈도우 전용")
class WindowsOcrTest(unittest.TestCase):
    def test_reads_text_in_pictures_and_pdf(self):
        try:
            from PIL import Image, ImageDraw, ImageFont
        except ImportError:
            self.skipTest("그림을 그릴 Pillow가 없음")
        import titles
        font_file = os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "Fonts", "malgun.ttf")
        if not os.path.exists(font_file):
            self.skipTest("맑은 고딕이 없음")
        with tempfile.TemporaryDirectory() as folder:
            image = Image.new("RGB", (1400, 400), "white")
            draw = ImageDraw.Draw(image)
            draw.text((40, 40), "2026 Spring Semester Syllabus", fill="black", font=ImageFont.truetype(font_file, 64))
            draw.text((40, 200), "한국어 수업 계획서 과제 안내", fill="black", font=ImageFont.truetype(font_file, 64))
            png = Path(folder) / "scan.png"
            image.save(png)
            pdf = Path(folder) / "scan.pdf"
            image.save(pdf)
            for path in (png,):
                text = titles.text(path)
                self.assertIn("Syllabus", text)
                self.assertIn("수업", text)
            self.assertTrue(titles.readable(pdf))
            blank = Path(folder) / "blank.png"
            Image.new("RGB", (400, 300), "white").save(blank)
            self.assertEqual(titles.text(blank), "")  # 글자가 없는 사진은 읽은 것으로 치지 않습니다.


if __name__ == "__main__":
    unittest.main()
