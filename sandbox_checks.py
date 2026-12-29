"""Opt-in synthetic live checks against the local sandbox."""

import ast
import base64
import io
import json
import time
import httpx
from PIL import Image, ImageDraw, ImageFont

client = httpx.Client(base_url="http://127.0.0.1:8765", timeout=180)
results = []


def run(name, request, verify, path="/v1/chat/completions"):
    start = time.perf_counter()
    result = {"case": name}
    try:
        res = client.post(path, json=request)
        data = res.json()
        res.raise_for_status()
        reply = data["choices"][0]["message"]["content"] if "choices" in data else data
        result.update(
            ok=bool(verify(reply)),
            sample=str(reply)[:210],
            cache=data.get("cache"),
            tokens=data.get("usage", {}).get("total_tokens"),
        )
    except Exception as exc:
        result.update(ok=False, error=str(exc)[:200])
    result["ms"] = round((time.perf_counter() - start) * 1000)
    results.append(result)
    print(result, flush=True)


def photo(fmt, small=False):
    im = Image.new("RGB", (840, 440), "white")
    draw = ImageDraw.Draw(im)
    if fmt == "WEBP":
        for x in (120, 320, 520):
            draw.ellipse((x, 120, x + 120, 240), fill="blue")
        draw.rectangle((120, 300, 240, 420), fill="red")
    else:
        draw.text(
            (24, 24),
            "NORTH MARKET\nDesk 8126\nPaper  $9.20\nInk   $13.05\nTOTAL $22.25",
            fill="black",
            font=ImageFont.truetype("consola.ttf", 17 if small else 44),
        )
    stream = io.BytesIO()
    im.save(stream, fmt)
    return base64.b64encode(stream.getvalue()).decode()


def ask(text, **options):
    return dict(messages=[{"role": "user", "content": text}], **options)


if __name__ == "__main__":
    run(
        "PNG receipt",
        ask("Extract the store, desk number, products and total.", image=photo("PNG")),
        lambda r: all(
            s in r.lower() for s in ["north", "8126", "paper", "ink", "22.25"]
        ),
    )
    run(
        "WebP counting",
        ask(
            "How many blue circles and red squares? Answer with just the two digits separated by a comma.",
            image=photo("WEBP"),
        ),
        lambda r: r.replace(" ", "").strip() == "3,1",
    )
    run(
        "JPEG small print to JSON",
        ask(
            "Extract desk and total as numbers with keys desk and total.",
            image=photo("JPEG", True),
            response_format={"type": "json_object"},
        ),
        lambda r: json.loads(r) == {"desk": 8126, "total": 22.25},
    )
    run(
        "Python",
        ask(
            "Write only a function named square(x) that returns x*x.",
            validate_as="python",
        ),
        lambda r: (
            ast.dump(ast.parse(r)) == ast.dump(ast.parse("def square(x): return x*x"))
        ),
    )
    run(
        "History",
        dict(
            messages=[
                {"role": "user", "content": "Remember project name Cedar."},
                {"role": "assistant", "content": "Got it."},
                {"role": "user", "content": "Which project name did I give? One word."},
            ]
        ),
        lambda r: r.lower().strip(". ") == "cedar",
    )
    run(
        "Mermaid",
        dict(
            prompt="Make a flowchart from Upload to Inspect to Export",
            kind="flowchart",
            direction="LR",
        ),
        lambda r: (
            "<svg" in r["svg"]
            and all(x in r["mermaid"].lower() for x in ("upload", "inspect", "export"))
        ),
        "/diagrams",
    )
    for i in range(2):
        run(
            ["Uncached text", "Cached repeat"][i],
            ask("Return only the result of 96 times 7.", cache_ttl=120),
            lambda r: r.strip() == "672",
        )
    with open("sandbox-results.json", "w", encoding="utf8") as out:
        json.dump(results, out, indent=2)
