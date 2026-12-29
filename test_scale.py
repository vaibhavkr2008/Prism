import json
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

import app
import memory
import records
from live import LiveError


def dialogue(term="violet"):
    messages = [
        {
            "role": "user",
            "content": "Dummy text " * 260
            + " Use "
            + term
            + " as the Atlas launch color.",
        },
        {"role": "assistant", "content": "Saved."},
    ]
    for i in range(60):
        messages += [
            {"role": "user", "content": f"Question {i} on food."},
            {"role": "assistant", "content": "Nutrition data " * 25},
        ]
    messages.append({"role": "user", "content": "What was the Atlas launch color?"})
    return messages


class Scale(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        isolated = patch.object(memory, "ROOT", Path(tmp.name))
        isolated.start()
        self.addCleanup(isolated.stop)
        self.client = TestClient(app.app)

    def test_context_metadata_and_limits(self):
        with patch.object(app, "generate", return_value=("violet", {})) as generate:
            response = self.client.post(
                "/v1/chat/completions",
                json={"messages": dialogue(), "budget": 1800, "pins": "Be brief."},
            )
            self.assertEqual(response.status_code, 200)
            packet = generate.call_args.args[0]
            context = response.json()["context"]
            self.assertEqual(context["characters"], len(packet) + len("Be brief."))
            self.assertLessEqual(context["characters"], 1800)
            self.assertIn("violet", packet)
            self.assertTrue(context["excerpts"])

    def test_unicode_and_large_message(self):
        turns = dialogue()
        turns[-3]["content"] = '🟪\\"\n' * 900
        for size in [512, 1200, 4096, 24000]:
            packet, _ = memory.context(turns, budget=size, pins="x" * 7)
            self.assertLessEqual(len(packet) + 7, size)
            self.assertEqual(json.loads(packet)["request"], turns[-1]["content"])

    def test_records(self):
        with closing(memory.database("demo")) as db:
            records.import_rows(
                db,
                "help.csv",
                [
                    {"id": "JOB-002", "group": "red", "text": "A" * 1350},
                    {"id": "JOB-010", "group": "green"},
                ],
            )
            self.assertEqual(records.counts(db)["total"], 2)
            direct = memory.search(db, "where is job-010?")
            self.assertEqual(direct[0]["row"], 2)
            self.assertEqual(len(direct), 1)
            self.assertEqual(len(records.counts(db, "group")["groups"]), 2)
            with self.assertRaises(ValueError):
                records.import_rows(db, "help.csv", [{"id": "OTHER"}, None])
            self.assertEqual(records.counts(db)["total"], 2)
            memory.search(db, "green")
            records.import_rows(db, "help.csv", [{"id": "NEW-101", "group": "new"}])
            self.assertEqual(memory.search(db, "green")[0]["id"], "NEW-101")
            self.assertEqual(records.counts(db)["total"], 1)
            with db:
                memory.remove(db, "help.csv")
            self.assertEqual(memory.search(db, "green"), [])
            self.assertEqual(records.counts(db)["total"], 0)

    def test_file_types_and_groups(self):
        for filename, text in [
            ("sample.csv", 'id,group\nAA-9,"b,c"\n'),
            ("sample.jsonl", '{"id":"AA-9","group":"b,c"}\n'),
        ]:
            path = memory.ROOT / filename
            path.write_text(text, encoding="utf8")
            with closing(memory.database("demo")) as db:
                records.import_rows(db, filename, records.read(path))
        result = self.client.post(
            "/records/count", json={"project": "demo", "field": "group"}
        )
        self.assertEqual(result.json()["groups"], [{"value": "b,c", "count": 2}])

    def test_project_and_session_access(self):
        with closing(memory.database("a")) as db:
            memory.remember(db, "left", "secret", "red")
            memory.remember(db, "right", "other", "blue")
            self.assertEqual(memory.search(db, "secret"), [])
            private = memory.search(db, "secret", session="right")
            self.assertEqual(len(private), 1)
            self.assertNotIn("secret", private[0]["text"])
            self.assertEqual(len(memory.history(db, "left")), 2)
        with closing(memory.database("b")) as db:
            self.assertEqual(memory.search(db, "secret", session="left"), [])

    def test_local_renderer(self):
        with patch.object(app, "generate") as model:
            for source in ["click X", "%%{init}%%", "<script>"]:
                self.assertEqual(
                    self.client.post(
                        "/diagrams/render", json={"source": source}
                    ).status_code,
                    422,
                )
            result = self.client.post(
                "/diagrams/render", json={"source": "flowchart TD\nA --> B"}
            )
            self.assertEqual(result.status_code, 200)
            self.assertIn("<svg", result.json()["svg"])
            model.assert_not_called()

    def test_invalid_id_and_multiple_records(self):
        with closing(memory.database("mini")) as db:
            records.import_rows(
                db,
                "demo.csv",
                [{"id": "A-01", "team": "x"}, {"id": "A-02", "team": "x"}],
            )
            self.assertEqual(memory.search(db, "A-99"), [])
            self.assertEqual(
                [r["id"] for r in memory.search(db, "Compare A-02 with A-01")],
                ["A-02", "A-01"],
            )

    def test_context_retrieval(self):
        with closing(memory.database("mini")) as db:
            records.import_rows(
                db,
                "demo.csv",
                [{"id": "A-01", "team": "x"}, {"id": "A-02", "team": "x"}],
            )
        question = [{"role": "user", "content": "Where is A-02?"}]
        text, refs = memory.context(question, project="mini", budget=512)
        self.assertEqual(len(refs), 1)
        self.assertEqual(refs[0]["id"], "A-02")
        self.assertNotIn("A-01", text)
        self.assertLessEqual(len(text), 512)

    def test_budget_errors(self):
        with self.assertRaises(LiveError):
            memory.context([{"role": "user", "content": "x" * 500}], budget=512)
