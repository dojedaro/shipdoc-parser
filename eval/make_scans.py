"""Turn doc.pdf into an image-only scan.pdf: 200 dpi, slightly rotated, blurred, noisy, JPEG.

python eval/make_scans.py eval/dev dev-noon dev-bdn
"""

from __future__ import annotations

import io
import sys
from pathlib import Path

import numpy as np
import pypdfium2 as pdfium
from PIL import Image, ImageFilter


def scan(folder: Path, seed: int) -> None:
    rng = np.random.default_rng(seed)
    pages = []
    pdf = pdfium.PdfDocument(str(folder / "doc.pdf"))
    for page in pdf:
        image = page.render(scale=200 / 72, grayscale=True).to_pil()
        image = image.rotate(float(rng.uniform(-0.7, 0.7)), Image.Resampling.BICUBIC, fillcolor=255)
        image = image.filter(ImageFilter.GaussianBlur(0.6))
        noisy = np.asarray(image, float) + rng.normal(0, 7, (image.height, image.width))
        buffer = io.BytesIO()
        Image.fromarray(np.clip(noisy, 0, 255).astype("uint8")).save(buffer, "JPEG", quality=60)
        pages.append(Image.open(buffer))
    pages[0].save(folder / "scan.pdf", save_all=True, append_images=pages[1:], resolution=200)


if __name__ == "__main__":
    for i, name in enumerate(sys.argv[2:]):
        scan(Path(sys.argv[1]) / name, i)
