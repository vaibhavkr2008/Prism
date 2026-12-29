import json
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

import app
import memory
from live import LiveError


class Tests(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(app.app)
        isolated = patch.object(app, "scheduler", app.Scheduler())
        isolated.start()
        self.addCleanup(isolated.stop)

    def test_schema_retry(self):
        with patch.object(
            app, "generate", side_effect=[("{}", {}), ('{"ok":true}', {})]
        ) as model:
            result = self.client.post(
                "/v1/chat/completions",
                json={
                    "messages": [{"role": "user", "content": "JSON"}],
                    "response_format": {
                        "type": "json_schema",
                        "json_schema": {
                            "schema": {"type": "object", "required": ["ok"]}
                        },
                    },
                },
            )
            self.assertEqual(result.status_code, 200)
            self.assertEqual(model.call_count, 2)
            self.assertEqual(
                json.loads(result.json()["choices"][0]["message"]["content"]),
                {"ok": True},
            )

    def test_quota(self):
        with (
            patch.object(app.scheduler, "limit", 7000),
            patch.object(
                app, "generate", return_value=("hello", {"totalTokenCount": 6000})
            ) as model,
        ):
            app.metered_call("hello", "")
            with self.assertRaises(LiveError) as error:
                app.metered_call("hello", "", wait=0)
            self.assertEqual(error.exception.status, 429)
            model.assert_called_once()

    def test_unsupported_converse_tools(self):
        response = self.client.post(
            "/model/gemini-4-live/converse", json={"toolConfig": {}}
        )
        self.assertEqual(response.status_code, 400)

    def test_reindex_and_session_scope(self):
        with (
            tempfile.TemporaryDirectory() as tmp,
            patch.object(memory, "ROOT", Path(tmp)),
        ):
            with closing(memory.database("test")) as db:
                memory.replace(db, "file", "old " * 500)
                memory.replace(db, "file", "new design")
                memory.remember(db, "a", "Which code?", "ORANGE")
                self.assertEqual(len(memory.search(db, "ORANGE")), 1)
                self.assertEqual(len(memory.search(db, "ORANGE", session="b")), 1)
                self.assertEqual(len(memory.search(db, "ORANGE", session="a")), 2)
                self.assertEqual(memory.search(db, "design")[0]["text"], "new design")
            with closing(memory.database("other")) as db:
                self.assertEqual(memory.search(db, "design"), [])

    def test_context(self):
        turns = [
            {"role": "assistant", "content": "x" * 5000},
            {"role": "user", "content": "recent"},
            {"role": "user", "content": "latest"},
        ]
        packet, _ = memory.context(turns, budget=512)
        self.assertEqual(json.loads(packet)["request"], "latest")
        self.assertEqual(json.loads(packet)["recent"], turns[1:2])
        with self.assertRaises(LiveError):
            memory.context(turns, pins="y" * 512, budget=512)


if __name__ == "__main__":
    unittest.main()
