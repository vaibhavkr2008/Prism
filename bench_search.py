"""Compare warm retrieval with the same project and labelled questions."""

import importlib.util
import json
import time
import random
import statistics
import sys
from contextlib import closing
from pathlib import Path

import memory
import bench_data as sample


def cases():
    data = list(sample.rows())
    assert len(data) == 19000
    chosen = random.Random(42).sample(range(len(data)), 40)
    for category in ("code", "fields", "paraphrase"):
        for i in chosen:
            rec = data[i]
            if category == "code":
                query = f"What is the resolution time for {rec['id']}?"
            else:
                problem = (
                    rec["issue"]
                    if category == "fields"
                    else sample.PRODUCTS[i // 1000][-1]
                )
                query = f"{rec['owner']} {rec['city']} {rec['device']} {problem}"
            yield category, query, rec["id"]


def run(module, project):
    out = {}
    with closing(module.database(project)) as db:
        assert db.execute("SELECT count(*) FROM chunks").fetchone()[0] == 19000
        out["disk_bytes"] = (
            Path(db.execute("PRAGMA database_list").fetchone()[2]).stat().st_size
        )
        for test in ["cold", "code", "fields", "paraphrase"]:
            trials = (
                [(k, q, target) for k, q, target in cases() if k == test]
                if test != "cold"
                else [
                    ("cold", "Who owns the Seattle printer with jammed sheets?", None)
                ]
            )
            times = []
            first = top = 0
            for _, q, target in trials:
                t = time.perf_counter()
                hits = module.search(db, q, 6)
                times.append((time.perf_counter() - t) * 1000)
                if target:
                    matches = [target in h["text"] for h in hits]
                    first += int(matches[0])
                    top += int(any(matches))
            out[test] = {
                "n": len(times),
                "p50_ms": round(statistics.median(times), 2),
                "p95_ms": round(sorted(times)[int(0.95 * len(times) + 0.999) - 1], 2),
                "first": first,
                "top6": top,
            }
            print(test, out[test], flush=True)
    return out


if __name__ == "__main__":
    target = sys.argv[1]
    module = memory
    if target == "before":
        spec = importlib.util.spec_from_file_location(
            "before", Path(".memory/before.py")
        )
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        module.ROOT = memory.ROOT
    stats = run(module, sys.argv[2] if len(sys.argv) > 2 else "prism19k")
    Path("search-" + target + ".json").write_text(json.dumps(stats, indent=2))
