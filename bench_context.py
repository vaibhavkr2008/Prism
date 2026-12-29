"""Controlled long-chat recall and 19k search stress cases."""

import json
import statistics
import random
import time
from contextlib import closing
from pathlib import Path
import importlib.util
import memory
import bench_data


def context_case(i):
    turns = [
        {
            "role": "user",
            "content": "Notes and preface. " * 100
            + f" The module-{i} seal color is amber-{i}.",
        },
        {"role": "assistant", "content": "Acknowledged."},
    ]
    for j in range(60):
        turns.extend(
            [
                {"role": "user", "content": f"Question {j} about scheduling."},
                {"role": "assistant", "content": "Timeline for the year. " * 16},
            ]
        )
    turns.append({"role": "user", "content": f"What is the module-{i} seal color?"})
    return turns


def run():
    results = {}
    if Path(".memory/before.py").exists():
        spec = importlib.util.spec_from_file_location("before", ".memory/before.py")
        old = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(old)
        for name, mod in [("before", old), ("after", memory)]:
            packed = [mod.context(context_case(i), budget=1800)[0] for i in range(40)]
            results[name] = {
                "retained": sum(f"amber-{i}" in p for i, p in enumerate(packed)),
                "max_characters": max(map(len, packed)),
                "over_budget": sum(len(p) > 1800 for p in packed),
            }
    with closing(memory.database("prism19k")) as db:
        data = list(bench_data.rows())
        rng = random.Random(14)
        results["counts"] = db.execute("SELECT count(*) FROM records").fetchone()[0]
        memory.search(db, "flickering display in Miami")
        for category in ["missing", "two_keys", "vague", "owner_omitted"]:
            times = []
            passed = 0
            for i in range(20):
                row = rng.choice(data)
                other = rng.choice(data)
                if category == "missing":
                    q = f"Where is INC-{99000 + i}?"
                elif category == "two_keys":
                    q = f"Compare {row['id']} and {other['id']}"
                elif category == "vague":
                    q = f"the {row['device']} in {row['city']}"
                else:
                    q = f"{row['city']} {row['device']} {row['issue']}"
                start = time.perf_counter()
                hits = memory.search(db, q)
                times.append((time.perf_counter() - start) * 1000)
                keys = {hit["id"] for hit in hits}
                if category == "missing":
                    passed += not hits
                elif category == "two_keys":
                    passed += keys == {row["id"], other["id"]}
                else:
                    passed += row["id"] in keys
            results[category] = {
                "passed": passed,
                "n": 20,
                "median_ms": round(statistics.median(times), 3),
            }
    packet, refs = memory.context(
        [{"role": "user", "content": "How many days for INC-07342?"}], "prism19k"
    )
    results["retrieved"] = {"refs": refs, "chars": len(packet)}
    Path("context-results.json").write_text(json.dumps(results, indent=2))
    print(results)


if __name__ == "__main__":
    run()
