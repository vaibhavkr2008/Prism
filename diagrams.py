import json
import os
import re
import subprocess
from pathlib import Path

from live import LiveError

PALETTES = {
    "dark": {
        "darkMode": True,
        "background": "#101827",
        "primaryColor": "#243858",
        "primaryTextColor": "#f1f5ff",
        "primaryBorderColor": "#7daafa",
        "lineColor": "#a4bbe1",
        "textColor": "#f1f5ff",
    },
    "light": {
        "background": "#ffffff",
        "primaryColor": "#e0efff",
        "primaryTextColor": "#152a42",
        "primaryBorderColor": "#245aa0",
        "lineColor": "#304968",
        "textColor": "#152a42",
    },
}


def render(source, theme="light", colors=None):
    if len(source.encode("utf-16-le")) // 2 > 50000:
        raise ValueError(
            "Mermaid source exceeds 50,000 UTF-16 units. Split the diagram."
        )
    palette = PALETTES[theme].copy()
    for name, value in (colors or {}).items():
        if (
            name not in palette
            or name == "darkMode"
            or not re.fullmatch("#[0-9a-fA-F]{6}", value)
        ):
            raise LiveError(
                "Use supported Mermaid color names and #RRGGBB values.", 400
            )
        palette[name] = value
    if re.search(r"(?im)^\s*(?:---|%%\{|click\b)|<\s*/?\s*[a-zA-Z]|url\s*\(", source):
        raise ValueError(
            "Use plain Mermaid with no HTML, links, front matter or directives."
        )
    try:
        base = Path(__file__).parent
        node = base / "node.exe"
        result = subprocess.run(
            [str(node) if node.exists() else "node", str(base / "render.mjs")],
            input=json.dumps({"source": source, "colors": palette}),
            capture_output=True,
            env={
                name: value
                for name, value in os.environ.items()
                if name != "GEMINI_API_KEY"
            },
            encoding="utf-8",
            timeout=25,
            check=True,
        )
    except subprocess.TimeoutExpired:
        raise ValueError(
            "Diagram exceeded 25 seconds. Reduce depth or split it into modules."
        ) from None
    except (OSError, subprocess.SubprocessError):
        raise LiveError(
            "Renderer unavailable. Check npm install and BROWSER_CHANNEL.", 503
        ) from None
    data = json.loads(result.stdout)
    if "error" in data:
        raise ValueError(data["error"])
    return data["svg"]
