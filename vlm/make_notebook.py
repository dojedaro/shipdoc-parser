"""Build vlm/colab.ipynb: one self-contained notebook that trains and evaluates on a free T4.

    python vlm/make_notebook.py

The code and the test pages (as JPEG) travel inside the notebook, so it runs without access
to the repository.
"""

from __future__ import annotations

import base64
import io
import json
import zipfile
from pathlib import Path

import pypdfium2 as pdfium

ROOT = Path(__file__).parents[1]
LONG_SIDE = 1120


def bundle() -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for name in ("common.py", "make_data.py", "train.py", "evaluate.py", "requirements.txt"):
            z.write(ROOT / "vlm" / name, f"vlm/{name}")
        z.write(ROOT / "eval" / "score.py", "eval/score.py")
        for split in ("heldout", "test2"):
            for folder in sorted(p.parent for p in (ROOT / "eval" / split).glob("*/truth.json")):
                inside = f"eval/{split}/{folder.name}"
                z.write(folder / "truth.json", f"{inside}/truth.json")
                for file in ("doc.pdf", "scan.pdf"):
                    if (folder / file).exists():
                        for i, page in enumerate(pdfium.PdfDocument(str(folder / file)), 1):
                            scale = LONG_SIDE / max(page.get_size())
                            jpeg = io.BytesIO()
                            image = page.render(scale=scale, grayscale=True).to_pil().convert("L")
                            image.save(jpeg, "JPEG", quality=62)
                            z.writestr(f"{inside}/{file}.{i}.jpg", jpeg.getvalue(), zipfile.ZIP_STORED)
    return buffer.getvalue()


def cell(kind: str, text: str) -> dict:
    data: dict = {"cell_type": kind, "metadata": {}, "source": text.strip("\n").splitlines(keepends=True)}
    if kind == "code":
        data |= {"execution_count": None, "outputs": []}
    return data


def main() -> None:
    blob = base64.b64encode(bundle()).decode()
    cells = [
        cell("markdown", """
# Fine-tuning Qwen2-VL-2B to read shipping documents

**To run:** Runtime > Change runtime type > **T4 GPU**, then Runtime > **Run all**. Keep the tab open.
The last cell downloads `results.zip`.

Trains QLoRA adapters on 700 synthetic pages, then scores the model before and after on 40 documents
that a different model wrote with its own generator. All names and voyages are fictional."""),
        cell("code", """
import subprocess, torch
assert torch.cuda.is_available(), "No GPU: Runtime > Change runtime type > T4 GPU, then Run all"
print(torch.cuda.get_device_name(0), torch.__version__)"""),
        cell("code", f"""
#@title Unpack the code and test pages {{ display-mode: "form" }}
import base64, io, os, zipfile
os.makedirs("/content/shipdoc", exist_ok=True)
zipfile.ZipFile(io.BytesIO(base64.b64decode("{blob}"))).extractall("/content/shipdoc")
os.chdir("/content/shipdoc")
print(sorted(os.listdir("vlm")))"""),
        cell("code", "!pip install -q -r vlm/requirements.txt"),
        cell("code", "!python vlm/make_data.py --train 700 --val 60"),
        cell("markdown", "## Before: the model as published"),
        cell("code", "!python vlm/evaluate.py --name zero-shot"),
        cell("markdown", "## Training"),
        cell("code", "!python vlm/train.py --epochs 2"),
        cell("markdown", "## After: the same test, the same prompt"),
        cell("code", "!python vlm/evaluate.py --name fine-tuned --adapter vlm/adapter"),
        cell("code", """
import json, shutil
for name in ("zero-shot", "fine-tuned"):
    s = json.load(open(f"vlm/results/{name}.json"))["summary"]
    print(name, {k: v["f1"] for k, v in s.items()})
shutil.rmtree("vlm/adapter/checkpoints", ignore_errors=True)
os.makedirs("out", exist_ok=True)
shutil.copytree("vlm/results", "out/results", dirs_exist_ok=True)
shutil.copytree("vlm/adapter", "out/adapter", dirs_exist_ok=True)
shutil.make_archive("/content/results", "zip", "out")
from google.colab import files
files.download("/content/results.zip")"""),
    ]  # fmt: skip
    notebook = {
        "cells": cells,
        "metadata": {
            "accelerator": "GPU",
            "colab": {"gpuType": "T4", "provenance": []},
            "kernelspec": {"display_name": "Python 3", "name": "python3"},
        },
        "nbformat": 4,
        "nbformat_minor": 0,
    }
    out = ROOT / "vlm" / "colab.ipynb"
    out.write_text(json.dumps(notebook), encoding="utf-8")
    print(f"{out}: {out.stat().st_size / 1e6:.1f} MB")


if __name__ == "__main__":
    main()
