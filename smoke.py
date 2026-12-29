"""Opt-in real Gemini smoke test. Only synthetic data is used."""

import ast
import json
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

import memory
from app import app

client = TestClient(app)


def post(route, **payload):
    response = client.post(route, json=payload)
    response.raise_for_status()
    return response.json()


class Smoke(unittest.TestCase):
    def test_adapter(self):
        with (
            tempfile.TemporaryDirectory() as tmp,
            patch.object(memory, "ROOT", Path(tmp)),
        ):
            with closing(memory.database("demo")) as db:
                memory.replace(
                    db,
                    "payments.py",
                    "processPayment uses ledger service Quartz. Retry exactly 3 times.",
                )
                memory.remember(
                    db,
                    "a",
                    "Remember the processPayment project code.",
                    "The project code is SILVER72.",
                )
                for index in range(6):
                    memory.remember(
                        db, "a", f"Another topic {index}", "Weather report " * 50
                    )

            response = post(
                "v1/chat/completions",
                project="demo",
                session="a",
                budget=2400,
                messages=[
                    {
                        "role": "user",
                        "content": "What project code did we choose for processPayment? Return it in field code.",
                    }
                ],
                response_format={
                    "type": "json_schema",
                    "json_schema": {
                        "name": "project",
                        "schema": {
                            "type": "object",
                            "required": ["code"],
                            "properties": {"code": {"const": "SILVER72"}},
                        },
                    },
                },
            )
            self.assertEqual(
                json.loads(response["choices"][0]["message"]["content"])["code"],
                "SILVER72",
            )
            print("Recall + JSON", response["sources"], response.get("usage"))

            diagram = post(
                "diagrams",
                project="demo",
                prompt="Show processPayment retrying the ledger by name.",
                colors={"primaryColor": "#c9efef"},
            )
            self.assertIn("Quartz", diagram["mermaid"])
            self.assertIn("<svg", diagram["svg"])
            print("Diagram", diagram["mermaid"], len(diagram["svg"]))

            source = "\n\n".join(
                f"def add_{i}(x):\n    return x + {i}" for i in range(20)
            )
            result = post(
                "model/gemini-4-live/converse",
                messages=[
                    {
                        "role": "user",
                        "content": [
                            {
                                "text": "Return the complete Python file with only add_13 changed to add 99 instead of 13.\n"
                                + source
                            }
                        ],
                    }
                ],
            )
            code = result["output"]["message"]["content"][0]["text"]
            self.assertEqual(
                ast.dump(ast.parse(code)),
                ast.dump(ast.parse(source.replace("+ 13", "+ 99"))),
            )
            print("Python", len(code.splitlines()), "lines", result.get("usage"))


if __name__ == "__main__":
    import getpass
    import os

    if not os.getenv("GEMINI_API_KEY"):
        os.environ["GEMINI_API_KEY"] = getpass.getpass("Gemini API key: ")
    unittest.main()
