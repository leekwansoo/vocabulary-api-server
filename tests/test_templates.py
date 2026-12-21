import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi import Request
from fastapi.testclient import TestClient

import main
from main import app
from utils.json2html import generate_audio_base64


class TemplateRouteTests(unittest.TestCase):
    def test_template_pages_render(self):
        with TestClient(app, base_url="http://localhost", client=("127.0.0.1", 12345)) as client:
            for path in ("/", "/add_word", "/mail_handler", "/subscriber_handler", "/trigger"):
                with self.subTest(path=path):
                    response = client.get(path)
                    self.assertEqual(response.status_code, 200)
                    self.assertIn("text/html", response.headers["content-type"])
                    self.assertIsInstance(response.context["request"], Request)

    def test_korean_text_uses_korean_audio(self):
        with patch("utils.json2html.gTTS") as text_to_speech:
            text_to_speech.return_value.write_to_fp.side_effect = lambda output: output.write(b"audio")
            audio = generate_audio_base64("안녕하세요")

        self.assertTrue(audio.startswith("data:audio/mpeg;base64,"))
        text_to_speech.assert_called_once_with(text="안녕하세요", lang="ko", slow=False)


class MailedWordsTests(unittest.TestCase):
    def test_mailed_words_preserve_categories(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "mailed.json"
            path.write_text(json.dumps([
                {"word": "science word", "category": "science"},
                {"word": "uncategorized word"},
            ]), encoding="utf-8")
            with patch.object(main, "PROJECT_ROOT", Path(directory)):
                with TestClient(app, base_url="http://localhost", client=("127.0.0.1", 12345)) as client:
                    response = client.get("/get_all_words/mailed")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            [entry["category"] for entry in response.json()["words"]],
            ["science", ""],
        )


class VocabularyImportTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.root = Path(self.directory.name)
        patcher = patch.object(main, "PROJECT_ROOT", self.root)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.client = TestClient(app, base_url="http://localhost", client=("127.0.0.1", 12345))
        self.addCleanup(self.client.close)

    def import_data(self, level, data):
        return self.client.post("/api/import-vocabulary", json={"level": level, "content": data})

    def test_import_merges_categories_and_skips_duplicates(self):
        path = self.root / "level3.json"
        original = {"general": [{"word": "Existing", "meaning": "original"}]}
        path.write_text(json.dumps(original), encoding="utf-8")
        incoming = {
            "science": [
                {"word": " existing ", "meaning": "replacement"},
                {"word": "New", "meaning": "새 단어", "expressions": ["example"]},
                {"word": "NEW", "meaning": "duplicate"},
            ],
            "general": [{"word": "EXISTING", "meaning": "duplicate"}],
        }
        response = self.import_data(3, json.dumps(incoming))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"added": 2, "skipped": 2, "level": 3})
        saved = json.loads(path.read_text(encoding="utf-8"))
        self.assertEqual(saved["general"], original["general"])
        self.assertEqual(saved["science"], incoming["science"][:2])

    def test_import_creates_missing_level_using_project_file_format(self):
        for level in (1, 2, 3):
            with self.subTest(level=level):
                source = Path(main.RESOURCE_ROOT) / f"level{level}.json"
                incoming = json.loads(source.read_text(encoding="utf-8"))
                expected = {}
                for category, entries in incoming.items():
                    words = set()
                    expected[category] = []
                    for entry in entries:
                        key = entry["word"].strip().casefold()
                        if key not in words:
                            expected[category].append(entry)
                            words.add(key)
                response = self.import_data(level, json.dumps(incoming))
                self.assertEqual(response.status_code, 200)
                self.assertEqual(response.json()["added"], sum(map(len, expected.values())))
                self.assertEqual(
                    json.loads((self.root / f"level{level}.json").read_text(encoding="utf-8")),
                    expected,
                )

    def test_invalid_upload_does_not_change_existing_file(self):
        path = self.root / "level1.json"
        original = '{"general":[{"word":"original"}]}'
        path.write_text(original, encoding="utf-8")
        for content in ('{', '[]', '{"general":[{"word":""}]}', '{"general":[{"word":"ok","expressions":"bad"}]}'):
            with self.subTest(content=content):
                self.assertEqual(self.import_data(1, content).status_code, 400)
                self.assertEqual(path.read_text(encoding="utf-8"), original)
        self.assertEqual(self.import_data(4, "{}").status_code, 422)
        self.assertEqual(path.read_text(encoding="utf-8"), original)

    def test_imported_level_still_supports_adding_words(self):
        response = self.import_data(1, '{"general":[{"word":"imported"}]}')
        self.assertEqual(response.status_code, 200)
        response = self.client.post("/add_word", json={"word": "added", "meaning": "example"})
        self.assertEqual(response.status_code, 200)
        saved = json.loads((self.root / "level1.json").read_text(encoding="utf-8"))
        self.assertEqual([entry["word"] for entry in saved["general"]], ["imported", "added"])

    def test_invalid_existing_file_is_not_overwritten(self):
        path = self.root / "level1.json"
        path.write_text("{", encoding="utf-8")
        response = self.import_data(1, '{"general":[{"word":"new"}]}')
        self.assertEqual(response.status_code, 500)
        self.assertEqual(path.read_text(encoding="utf-8"), "{")

    def test_cross_origin_import_is_rejected(self):
        response = self.client.post(
            "/api/import-vocabulary",
            headers={"origin": "http://example.com"},
            json={"level": 1, "content": "{}"},
        )
        self.assertEqual(response.status_code, 403)
        self.assertFalse((self.root / "level1.json").exists())


if __name__ == "__main__":
    unittest.main()
