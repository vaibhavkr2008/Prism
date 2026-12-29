import base64
import io
import warnings
from PIL import Image, ImageOps
from live import LiveError


def prepare_image(data):
    try:
        if data.startswith("data:"):
            data = data.split(",", 1)[1]
        raw = base64.b64decode(data, validate=True)
        if len(raw) > 8 * 1024 * 1024:
            raise LiveError("Image exceeds 8 MB.", 413)
        with warnings.catch_warnings(), Image.open(io.BytesIO(raw)) as pic:
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            if pic.format not in ("PNG", "JPEG", "WEBP") or getattr(
                pic, "is_animated", False
            ):
                raise LiveError("Choose a single PNG, JPEG or WebP image.", 415)
            if pic.width * pic.height > 20000000:
                raise LiveError("Choose an image under 20 megapixels.", 413)
            image = ImageOps.exif_transpose(pic)
            image.thumbnail((2048, 2048))
            if image.has_transparency_data:
                rgba = image.convert("RGBA")
                image = Image.new("RGB", rgba.size, "white")
                image.paste(rgba, mask=rgba.getchannel("A"))
            stream = io.BytesIO()
            image.convert("RGB").save(stream, format="JPEG", quality=94)
            return base64.b64encode(stream.getvalue()).decode()
    except (
        ValueError,
        IndexError,
        OSError,
        SyntaxError,
        Image.DecompressionBombError,
        Image.DecompressionBombWarning,
    ):
        raise LiveError(
            "Could not read image. Choose a valid PNG, JPEG or WebP.", 400
        ) from None
