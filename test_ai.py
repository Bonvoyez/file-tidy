import hashlib
import io
import json
import tempfile
import unittest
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
            with mock.patch("urllib.request.urlopen", return_value=io.BytesIO(json.dumps({"tag_name": tag}).encode())):
                self.assertEqual(update.newer_version(), want, tag)

    def test_stays_quiet_without_internet(self):
        with mock.patch("urllib.request.urlopen", side_effect=OSError):
            self.assertIsNone(update.newer_version())


if __name__ == "__main__":
    unittest.main()
