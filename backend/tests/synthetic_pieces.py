"""Draw sheet music with a known heading. All titles and names are made up."""
import io

import numpy as np
import pymupdf as fitz
from PIL import Image, ImageFilter

PART = ("left", 40, 12, "helv", "1. Trompete in B")


def title(text, size=24, y=50):
    return ("center", y, size, "tibo", text)


def right(text, y=80):
    return ("right", y, 10, "tiro", text)


def piece(*texts, metadata=None, size=(595, 842), pages=1):
    """A PDF with a text layer. Each text is (side, y, font size, font, text)."""
    document = fitz.open()
    width, height = size
    for _ in range(pages):
        page = document.new_page(width=width, height=height)
        for top in range(135, height - 30, 60):
            for line in range(5):
                page.draw_line((45, top + 5 * line), (width - 45, top + 5 * line), width=0.5)
            for note in range((width - 120) // 27):
                x, y = 75 + note * 27, top + 20 - (note * 7 + top // 60) % 9 * 2.5
                page.draw_oval(fitz.Rect(x - 3, y - 2.2, x + 3, y + 2.2), fill=(0, 0, 0))
                page.draw_line((x + 3, y), (x + 3, y - 17), width=0.7)
    for side, y, font_size, font, text in texts:
        length = fitz.get_text_length(text, font, font_size)
        x = {"left": 45, "center": (width - length) / 2, "right": width - 45 - length}[side]
        document[0].insert_text((x, y + 10), text, fontsize=font_size, fontname=font)
    if metadata:
        document.set_metadata(metadata)
    return document


def scanned(document, angle=0.8, turn=0):
    """The same pages as slightly skewed, noisy images without a text layer. turn is in quarter turns."""
    result = fitz.open()
    noise = np.random.default_rng(1)
    for page in document:
        pixmap = page.get_pixmap(dpi=200, colorspace=fitz.csGRAY)
        image = Image.frombytes("L", (pixmap.width, pixmap.height), pixmap.samples)
        image = image.rotate(angle, resample=Image.Resampling.BICUBIC, fillcolor=255).filter(ImageFilter.GaussianBlur(0.8))
        pixels = np.asarray(image).astype(np.int16)
        pixels = np.clip(pixels * 0.85 + 20 + noise.normal(0, 8, pixels.shape), 0, 255).astype(np.uint8)
        image = Image.fromarray(pixels).rotate(90 * turn, expand=True)
        output = io.BytesIO()
        image.save(output, "JPEG", quality=70)
        sheet = result.new_page(width=image.width * 72 / 200, height=image.height * 72 / 200)
        sheet.insert_image(sheet.rect, stream=output.getvalue())
    result.set_metadata(document.metadata)
    return result
