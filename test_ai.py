import hashlib
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import ai
import options
import tidy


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

    def test_only_unruled_named_files_are_asked(self):
        self.make("통계 강의.pdf", "무제.txt", "setup.exe", "영수증.pdf")
        plan = tidy.make_plan(self.root, options.Options(words=[["영수증", "영수증"]]))
        self.assertEqual([m.src.name for m in tidy.ai_candidates(plan)], ["통계 강의.pdf"])

    def test_ai_changes_preview_only_and_can_be_undone(self):
        self.make("통계 강의.pdf")
        plan = tidy.make_plan(self.root)
        tidy.apply_ai(plan, {"통계 강의.pdf": "학업"})
        self.assertTrue((self.root / "통계 강의.pdf").exists())
        self.assertEqual(plan.moves[0].dst, self.root / "학업" / "통계 강의.pdf")
        tidy.execute(plan)
        tidy.undo(self.root)
        self.assertEqual([p.name for p in self.root.iterdir()], ["통계 강의.pdf"])

    def test_ai_cannot_leave_the_folder(self):
        self.make("a note.pdf")
        for folder in ("..", "../out", "a/b", "/tmp", ""):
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
            self.assertEqual(body["messages"][-1]["content"], "f.pdf")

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

    def test_folder_list_is_cleaned(self):
        self.assertEqual(ai.parse_folders(" 학업, ../x, -, 업무,학업, "), ["학업", "업무"])


if __name__ == "__main__":
    unittest.main()
