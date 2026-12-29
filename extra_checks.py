"""Additional opt-in live probes, all synthetic."""

import io
import base64
import json
import time
from PIL import Image, ImageDraw, ImageFont
from sandbox_checks import client, ask, run, results


def chart():
    pic = Image.new("RGB", (640, 390), "#ffffff")
    canvas = ImageDraw.Draw(pic)
    for pos, (key, n) in enumerate([("ANT", 3), ("BEE", 9), ("FOX", 5)]):
        x = 80 + pos * 180
        canvas.rectangle((x, 320 - 30 * n, x + 84, 320), fill="#126593")
        canvas.text(
            (x, 330), key, font=ImageFont.truetype("arial.ttf", 32), fill="#111111"
        )
    buf = io.BytesIO()
    pic.save(buf, "PNG")
    return base64.b64encode(buf.getvalue()).decode()


if __name__ == "__main__":
    run(
        "Bar chart",
        ask(
            "Read the labels from tallest bar to shortest. Commas only.", image=chart()
        ),
        lambda r: r.strip(". ").upper().replace(" ", "") == "BEE,FOX,ANT",
    )
    run(
        "Document summary",
        ask(
            "In one sentence summarize who owns the project and deadline. Attached note: Ori owns migration. Deadline April 12. Ice cream Friday."
        ),
        lambda r: "ori" in r.lower() and "april 12" in r.lower(),
    )
    run(
        "Translation",
        ask("Translate good night into Spanish. Output only the translation."),
        lambda r: "buenas noches" in r.lower(),
    )
    run(
        "Schema",
        ask(
            "Return fruit lime and count 4.",
            response_format={
                "type": "json_schema",
                "json_schema": {
                    "schema": {
                        "type": "object",
                        "required": ["fruit", "count"],
                        "properties": {
                            "fruit": {"const": "lime"},
                            "count": {"const": 4},
                        },
                    }
                },
            },
        ),
        lambda r: json.loads(r) == {"fruit": "lime", "count": 4},
    )
    run(
        "Boto3 HTTP shape",
        dict(
            messages=[
                {
                    "role": "user",
                    "content": [{"text": "Reply with the single word kiwi."}],
                }
            ]
        ),
        lambda r: (
            r["output"]["message"]["content"][0]["text"].lower().strip(". ") == "kiwi"
        ),
        "/model/gemini-4-live/converse",
    )
    start = time.monotonic()
    j = client.post("/jobs", json=ask("Return exactly 'cyan' without quotes."))
    j.raise_for_status()
    ack = round((time.monotonic() - start) * 1000)
    status = client.get("/jobs/" + j.json()["id"]).json()
    while status["status"] in ("queued", "running") and time.monotonic() - start < 120:
        time.sleep(0.15)
        status = client.get("/jobs/" + j.json()["id"]).json()
    content = status.get("result", {}).get("choices", [{"message": {"content": ""}}])[
        0
    ]["message"]["content"]
    results.append(
        dict(
            case="Background job",
            ok=content.lower().strip(". ") == "cyan",
            sample=content,
            ms=round((time.monotonic() - start) * 1000),
            ack=ack,
        )
    )
    print(results[-1])
    with open("extra-results.json", "w") as f:
        json.dump(results, f, indent=2)
