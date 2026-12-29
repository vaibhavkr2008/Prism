import base64
import io
import os
import warnings
from pathlib import Path

from fastapi import Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from PIL import Image, ImageOps
from pypdf import PdfReader

from live import LiveError, MODEL

ROOT = Path(__file__).parent
WEB = ROOT / "web"
MODULES = ROOT / "node_modules"


from sandbox_image import prepare_image as prepare_image


def mount(app):
    @app.post("/records/import")
    async def upload_records(request: Request, project:str, filename:str, key:str="id"):
        import re
        import tempfile
        import records
        import memory
        from contextlib import closing
        from starlette.concurrency import run_in_threadpool
        if not re.fullmatch(r"[\w .-]{1,140}\.(csv|jsonl|ndjson)",filename,re.I):
            raise LiveError("Choose a CSV or JSONL dataset.",400)
        with tempfile.TemporaryDirectory() as scratch:
            path=Path(scratch)/filename
            received=0
            with path.open("wb") as out:
                async for chunk in request.stream():
                    received+=len(chunk)
                    if received>32*1024*1024:
                        raise LiveError("Import a file up to 32 MiB.",413)
                    out.write(chunk)
            def load():
                with closing(memory.database(project)) as db:
                    try:
                        return {"indexed":records.import_rows(db,filename,records.read(path),key)}
                    except ValueError as exc:
                        raise LiveError(str(exc)[:150],400) from None
            return await run_in_threadpool(load)

    @app.get("/docs", include_in_schema=False)
    def docs():
        return FileResponse(WEB / "docs.html")

    @app.middleware("http")
    async def local(request: Request, call_next):
        if (
            request.headers.get("sec-fetch-site") == "cross-site"
            and request.method == "POST"
        ):
            return JSONResponse({"error": {"message": "Use the local sandbox."}}, 403)
        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; img-src 'self' data: blob:; style-src 'self' 'unsafe-inline'; object-src 'none'; frame-ancestors 'none'"
        )
        return response

    @app.get("/", include_in_schema=False)
    def home():
        return FileResponse(WEB / "index.html")

    @app.get("/sandbox/status")
    def status():
        return {"configured": bool(os.getenv("GEMINI_API_KEY")), "model": MODEL}

    @app.post("/sandbox/pdf")
    async def pdf(request: Request):
        return await extract_pdf(request)

    @app.get("/assets/{name}", include_in_schema=False)
    def asset(name: str):
        paths = {
            "zip.js":"fflate/umd/index.js",
            "inter.woff2": "@fontsource-variable/inter/files/inter-latin-wght-normal.woff2",
            "manrope.woff2": "@fontsource-variable/manrope/files/manrope-latin-wght-normal.woff2",
            "marked.js": "marked/lib/marked.umd.js",
            "purify.js": "dompurify/dist/purify.min.js",
        }
        if name in ("swagger-ui.css", "swagger-ui-bundle.js"):
            return FileResponse(MODULES / "swagger-ui-dist" / name)
        if name not in paths:
            raise LiveError("Unknown asset.", 404)
        return FileResponse(MODULES / paths[name])

    app.mount(
        "/icons",
        StaticFiles(directory=MODULES / "lucide-static" / "icons"),
        name="icons",
    )
    app.mount("/web", StaticFiles(directory=WEB), name="web")


async def extract_pdf(request):
    raw = bytearray()
    async for chunk in request.stream():
        raw.extend(chunk)
        if len(raw) > 8 * 1024 * 1024:
            raise LiveError("PDF exceeds 8 MB.", 413)
    try:
        reader = PdfReader(io.BytesIO(raw), strict=True)
        if reader.is_encrypted or len(reader.pages) > 20:
            raise LiveError("Choose an unlocked PDF of at most 20 pages.", 400)
        text = "\n".join(page.extract_text() for page in reader.pages).strip()
    except LiveError:
        raise
    except Exception:
        raise LiveError("Could not read PDF.", 400) from None
    if not text:
        raise LiveError("No selectable text. Attach a page screenshot to scan it.", 400)
    if len(text) > 20000:
        raise LiveError("Choose a shorter PDF, up to 20,000 characters.", 413)
    return {"text": text}
