"""Reproducible synthetic records. No customer files or remote services."""

import csv
import itertools
from pathlib import Path

PRODUCTS = [
    ("printer", "paper feed jam", "sheets stuck"),
    ("router", "wireless signal lost", "wifi disconnects"),
    ("laptop", "battery drains overnight", "loses charge while sleeping"),
    ("camera", "lens will not focus", "blurry photos"),
    ("keyboard", "unresponsive keys", "typing fails"),
    ("tablet", "broken display glass", "cracked screen"),
    ("scanner", "vertical streaks", "lines in scans"),
    ("monitor", "backlight flicker", "display flashes"),
    ("headset", "microphone silent", "voice cannot be heard"),
    ("phone", "charging port loose", "power cable falls out"),
    ("server", "disk full", "storage exhausted"),
    ("switch", "ethernet port failure", "wired network down"),
    ("speaker", "audio distortion", "sound crackles"),
    ("mouse", "scroll wheel jam", "cannot scroll"),
    ("projector", "lamp failure", "bulb burnt out"),
    ("watch", "clock drifts", "time incorrect"),
    ("desktop", "fan noise", "loud cooling system"),
    ("modem", "sync timeout", "connection timed out"),
    ("drone", "propeller damaged", "broken rotor"),
]
CITIES = "Seattle Denver Austin Boston Dallas Portland Miami Phoenix Chicago Atlanta Raleigh Oakland Buffalo Tulsa Baltimore Orlando Memphis Houston Detroit Tucson".split()
NAMES = "Ari Bello Cora Dru Evan Felicity Gita Harper Indigo Juno Karl Liam Mila Noor Owen Pia Quinn Rose Saul Tina Uma Victor Wes Xena Yan Zoe Hugo Finn Reed Otto Mina Emma Will Zara Iris Ray Lucy Niko Theo Jade Drew Soren Leo Ruby Ada Vera Mark Tory Eric Lily".split()


def rows():
    for n, ((product, issue, _), city, owner) in enumerate(
        itertools.product(PRODUCTS, CITIES, NAMES), 1
    ):
        yield {
            "id": f"INC-{n:05d}",
            "city": city,
            "owner": owner,
            "device": product,
            "issue": issue,
            "days": str(1 + (n * 17) % 43),
        }


if __name__ == "__main__":
    path = Path(".memory/benchmark19k.csv")
    path.parent.mkdir(exist_ok=True)
    with path.open("w", newline="", encoding="utf8") as f:
        writer = csv.DictWriter(f, fieldnames=list(next(rows())))
        writer.writeheader()
        writer.writerows(rows())
    print(path)
