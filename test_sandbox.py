import base64
import io
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient
from PIL import Image
from pypdf import PdfWriter
from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject

import app
from live import LiveError
from sandbox import prepare_image


def sample(fmt="PNG", size=(100, 100)):
    stream = io.BytesIO()
    Image.new("RGBA" if fmt == "PNG" else "RGB", size).save(stream, fmt)
    return base64.b64encode(stream.getvalue()).decode()


def document(text="", pages=1, password=None):
    doc = PdfWriter()
    for _ in range(pages):
        page = doc.add_blank_page(width=600, height=800)
        if text:
            font = DictionaryObject(
                {
                    NameObject("/Type"): NameObject("/Font"),
                    NameObject("/Subtype"): NameObject("/Type1"),
                    NameObject("/BaseFont"): NameObject("/Helvetica"),
                }
            )
            page[NameObject("/Resources")] = DictionaryObject(
                {NameObject("/Font"): DictionaryObject({NameObject("/F1"): font})}
            )
            stream = DecodedStreamObject()
            stream.set_data(f"BT /F1 14 Tf 22 700 Td ({text}) Tj ET".encode())
            page[NameObject("/Contents")] = stream
    if password:
        doc.encrypt(password)
    buffer = io.BytesIO()
    doc.write(buffer)
    return buffer.getvalue()


class SandboxTests(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(app.app)
        patcher = patch.object(app, "scheduler", app.Scheduler())
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_assets(self):
        for url in [
            "/",
            "/web/ui.js",
            "/web/style.css",
            "/docs",
            "/assets/marked.js",
            "/assets/purify.js",
            "/assets/inter.woff2",
            "/assets/swagger-ui.css",
            "/assets/swagger-ui-bundle.js",
        ]:
            response = self.client.get(url)
            self.assertEqual(response.status_code, 200, url)
            self.assertIn(
                "frame-ancestors 'none'", response.headers["content-security-policy"]
            )
        self.assertEqual(self.client.get("/assets/app.py").status_code, 404)

    def test_images(self):
        for fmt in ("PNG", "JPEG", "WEBP"):
            jpeg = prepare_image(sample(fmt, (3000, 1000)))
            with Image.open(io.BytesIO(base64.b64decode(jpeg))) as pic:
                self.assertEqual(pic.format, "JPEG")
                self.assertEqual(pic.width, 2048)
                if fmt == "PNG":
                    self.assertEqual(pic.getpixel((1, 1)), (255, 255, 255))

    def test_wrong_image(self):
        for data, status in [
            ("bad data", 400),
            ("data:image/png", 400),
            (sample("GIF"), 415),
            (sample("BMP"), 415),
        ]:
            with self.assertRaises(LiveError) as ex:
                prepare_image(data)
            self.assertEqual(ex.exception.status, status)

    def test_invalid_image_requests_never_reach_provider(self):
        body = {"messages": [{"role": "user", "content": "test"}], "image": sample()}
        with patch.object(app, "generate") as fn:
            for change, status in [
                ({"cache_ttl": 60}, 400),
                ({"image": "xxx"}, 400),
                ({"image": "A" * 11200001}, 422),
                ({"image": ""}, 422),
                ({"image": sample("GIF")}, 415),
            ]:
                r = self.client.post("/v1/chat/completions", json={**body, **change})
                self.assertEqual(r.status_code, status)
            fn.assert_not_called()

    def test_image_forwarded_only_on_attached_turn(self):
        with patch.object(app, "generate", return_value=("OK", {})) as fn:
            body = {"messages": [{"role": "user", "content": "What do you see?"}]}
            r = self.client.post(
                "/v1/chat/completions",
                json={**body, "image": "data:image/png;base64," + sample()},
            )
            self.assertEqual(r.status_code, 200)
            self.assertEqual(fn.call_args.kwargs["image"], prepare_image(sample()))
            self.assertNotIn(sample(), fn.call_args.args[0])
            self.client.post("/v1/chat/completions", json=body)
            self.assertNotIn("image", fn.call_args.kwargs)

    def test_pdf_extraction(self):
        r = self.client.post("/sandbox/pdf", content=document("Blue spruce"))
        self.assertEqual(r.json(), {"text": "Blue spruce"})

    def test_unreadable_pdfs(self):
        for raw in (
            document(),
            document(pages=21),
            document(password="sample"),
            b"broken",
        ):
            r = self.client.post("/sandbox/pdf", content=raw)
            self.assertEqual(r.status_code, 400)

    def test_cross_site_post_and_status(self):
        res = self.client.post(
            "/sandbox/pdf", headers={"sec-fetch-site": "cross-site"}, content=b"test"
        )
        self.assertEqual(res.status_code, 403)
        self.assertEqual(
            set(self.client.get("/sandbox/status").json()), {"model", "configured"}
        )

    def test_diagrams_forward_request(self):
        with (
            patch.object(app, "generate", return_value=("flowchart TD\nA-->B", {})),
            patch.object(app, "render", return_value="<svg/>"),
        ):
            res = self.client.post(
                "/diagrams",
                json={"prompt": "A to B", "direction": "TD", "theme": "dark"},
            )
            self.assertEqual(res.json()["svg"], "<svg/>")

    def test_validation_and_context_overflow(self):
        body = {"messages": [{"role": "user", "content": "q" * 513}], "budget": 512}
        self.assertEqual(
            self.client.post("/v1/chat/completions", json=body).status_code, 413
        )
        body.pop("budget")
        with patch.object(app, "generate", return_value=("a", {})) as fn:
            result = self.client.post(
                "/v1/chat/completions",
                json={**body, "response_format": {"type": "json_object"}},
            )
            self.assertEqual(result.status_code, 502)
            self.assertEqual(fn.call_count, 2)
