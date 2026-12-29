"""Check local rendering limits with synthetic input. No Gemini request."""
import json
from pathlib import Path
from bench_mermaid import graph, inspect

prefix = "flowchart TD\nA-->B\n%% "
results = []
for size in [50000, 50001]:
    row = inspect(prefix + "x" * (size - len(prefix)))
    row["test"] = "two nodes padded with a comment"
    results.append(row)
for nodes in [1501, 1502]:
    row = inspect(graph(nodes))
    row["test"] = f"{nodes}-node synthetic tree"
    results.append(row)
print(json.dumps(results, indent=2))
assert results[0].get("nodes") == 2 and "error" in results[1]
assert results[2].get("edges") == 1500 and "error" in results[3]
