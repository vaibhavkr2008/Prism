"""Offline evidence checks. Run from any working directory. No provider access."""
import json
import re
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def check(condition, label):
    if not condition:
        raise ValueError(label)
    print("PASS", label)


def verify_tree(file):
    source = file.read_text(encoding="utf-8")
    n = int(file.stem.split("-")[1])
    header, *lines = source.strip().splitlines()
    if not re.fullmatch(r"flowchart (TD|TB)", header):
        raise ValueError("Expected top-down flowchart")
    expected = {((i - 1) // 4, i) for i in range(1, n)}
    edges = set()
    for line in lines:
        match = re.fullmatch(r"\s*N(\d+)\s*-->\s*N(\d+)\s*", line)
        if not match:
            raise ValueError("Unexpected tree syntax in " + file.name)
        edges.add(tuple(map(int, match.groups())))
    check(len(lines) == len(edges) and edges == expected, f"{file.name} · {n} nodes · {len(edges)} correct edges")
    return n, len(source)


def verify_roadmap(file):
    elements = list(ET.parse(file).getroot().iter())
    def count(name):
        return sum(name in el.get("class", "").split() for el in elements)
    expected = (15, 14) if file.stem == "auto" else (22, 21)
    check((count("node"), count("flowchart-link")) == expected, f"{file.stem} · SVG nodes and edges")
    check(not any(el.tag.endswith(("script", "iframe")) or any(attr.lower().startswith("on") for attr in el.attrib) for el in elements), "No scripts or event attributes in " + file.name)
    source = file.with_suffix(".mmd").read_text(encoding="utf8")
    check("mongodb" in source.lower() and "analyst" in source.lower(), "Prompt subject in " + file.stem)


if __name__ == "__main__":
    results = json.loads((ROOT / "mermaid/limits.json").read_text())
    for path in sorted((ROOT / "mermaid").glob("tree-*.mmd")):
        nodes, chars = verify_tree(path)
        check(any(row["nodes"] == nodes and row["chars"] == chars and row["exact"] for row in results), "Source length in recorded run")
    for path in sorted((ROOT / "roadmap").glob("*.svg")):
        verify_roadmap(path)
    for path in sorted(ROOT.rglob("*.json")):
        json.loads(path.read_text(encoding="utf8"))
    browser = json.loads((ROOT / "browser-results.json").read_text())
    check(len(browser["passed"]) == 17 and not browser["errors"], "Browser result file")
    print("Saved evidence verified. Timings and provider identity require a fresh live run.")
