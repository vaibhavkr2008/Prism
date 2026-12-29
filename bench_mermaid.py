"""Render known graph sizes locally, counting the actual SVG nodes."""

from diagrams import render
from live import LiveError
import time
import xml.etree.ElementTree as ET
import json
import sys


def graph(n, style="tree"):
    head = "flowchart TD\n"
    return head + "\n".join(
        f"N{(i - 1) // 4 if style == 'tree' else i - 1} --> N{i}" for i in range(1, n)
    )


def inspect(source):
    start = time.perf_counter()
    row = {"chars": len(source)}
    try:
        svg = render(source)
        items = ET.fromstring(svg).iter()
        row["nodes"] = row["edges"] = 0
        for element in items:
            classes = element.get("class", "").split()
            if "node" in classes:
                row["nodes"] += 1
            if "flowchart-link" in classes:
                row["edges"] += 1
        row["svg_bytes"] = len(svg.encode())
    except (LiveError, ValueError, ET.ParseError) as exc:
        row["error"] = str(exc)[:150]
    row["ms"] = round((time.perf_counter() - start) * 1000)
    return row


if __name__ == "__main__":
    result = []
    for mode, counts in [
        ("tree", [502, 750, 1000, 1501, 1502]),
        ("chain", [750, 1000]),
    ]:
        for count in counts:
            row = {"shape": mode, "requested": count, **inspect(graph(count, mode))}
            print(row, flush=True)
            result.append(row)
    with open(sys.argv[1], "w") as out:
        json.dump(result, out, indent=2)
