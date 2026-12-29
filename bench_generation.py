"""Opt-in live test. Runs against the local adapter with synthetic prompts."""

import httpx
import time
import json
import xml.etree.ElementTree as ET


def measure(n):
    start = time.perf_counter()
    row = {"requested": n}
    try:
        res = httpx.post(
            "http://127.0.0.1:8765/diagrams",
            timeout=320,
            json={
                "prompt": f"Create an exact 4-ary tree with {n} nodes. IDs N0 through N{n - 1}. For each integer i from 1 to {n - 1} inclusive, write one edge Nfloor((i-1)/4) --> Ni, using computed decimal numbers, starting with N0 --> N1, N0 --> N2. No labels, grouping, chained lines, ellipses, comments or extra nodes. Write every edge.",
                "direction": "TD",
                "wait_seconds": 120,
            },
        )
        data = res.json()
        row["status"] = res.status_code
        if res.is_success:
            from pathlib import Path

            Path(f"tree-{n}.mmd").write_text(data["mermaid"], encoding="utf8")
            nodes = set()
            edges = set()
            for el in ET.fromstring(data["svg"]).iter():
                classes = el.get("class", "").split()
                if "node" in classes:
                    nodes.add(el.get("data-id") or el.get("id").split("-")[-2])
                if "flowchart-link" in classes:
                    edges.add(tuple(el.get("id").split("_")[1:3]))
            row.update(
                chars=len(data["mermaid"]),
                nodes=len(nodes),
                edges=len(edges),
                exact=nodes == {f"N{i}" for i in range(n)}
                and edges == {(f"N{(i - 1) // 4}", f"N{i}") for i in range(1, n)},
            )
        else:
            row["error"] = data.get("error", {}).get("message", "Error")
    except Exception as exc:
        row["error"] = str(exc)[:160]
    row["ms"] = round((time.perf_counter() - start) * 1000)
    return row


if __name__ == "__main__":
    rows = []
    for size in (25, 100, 250, 500):
        row = measure(size)
        print(row, flush=True)
        rows.append(row)
        with open("mermaid-live.json", "w") as f:
            json.dump(rows, f, indent=2)
        if row.get("status") in (401, 429, 503, 504):
            break
