"""Score field extraction on the test documents, before and after fine-tuning.

    python vlm/evaluate.py --name zero-shot
    python vlm/evaluate.py --name fine-tuned --adapter vlm/adapter

The test documents (eval/heldout and eval/test2) were written by another model with its own
generator; no training page shares their code, names or layouts. Every page goes to the model
on its own, and the first page that states a field wins, for every model alike.
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path
from typing import Any

import pypdfium2 as pdfium
import torch
from common import MODEL, message, parse_answer
from PIL import Image
from transformers import AutoProcessor, BitsAndBytesConfig, Qwen2VLForConditionalGeneration

ROOT = Path(__file__).parents[1]
sys.path.insert(0, str(ROOT / "eval"))
from score import score_fields

LONG_SIDE = 1120


def pages(path: Path) -> list[Image.Image]:
    """Page images of a PDF, or the JPEG copies (`doc.pdf.1.jpg`) that the Colab bundle ships."""
    copies = sorted(path.parent.glob(f"{path.name}.*.jpg"), key=lambda p: int(p.suffixes[-2][1:]))
    if copies:
        return [Image.open(p).convert("RGB") for p in copies]
    if not path.exists():
        return []
    pdf = pdfium.PdfDocument(str(path))
    out = []
    for page in pdf:
        scale = LONG_SIDE / max(page.get_size())
        out.append(page.render(scale=scale, grayscale=True).to_pil().convert("RGB"))
    return out


def load(name: str, adapter: Path | None, four_bit: bool) -> tuple[Any, Any]:
    options: dict[str, Any] = {}
    if four_bit:
        config = BitsAndBytesConfig(
            load_in_4bit=True,
            bnb_4bit_quant_type="nf4",
            bnb_4bit_use_double_quant=True,
            bnb_4bit_compute_dtype=torch.float16,
        )
        options = {"quantization_config": config, "device_map": {"": 0}, "dtype": torch.float16}
    model = Qwen2VLForConditionalGeneration.from_pretrained(name, **options)
    if adapter:
        from peft import PeftModel

        model = PeftModel.from_pretrained(model, adapter)
    return model.eval(), AutoProcessor.from_pretrained(name)


@torch.inference_mode()
def ask(model: Any, processor: Any, image: Image.Image, max_new_tokens: int) -> str:
    prompt = processor.apply_chat_template(message(), tokenize=False, add_generation_prompt=True)
    batch = processor(text=[prompt], images=[image], return_tensors="pt").to(model.device)
    out = model.generate(**batch, max_new_tokens=max_new_tokens, do_sample=False)
    return processor.batch_decode(out[:, batch["input_ids"].shape[1] :], skip_special_tokens=True)[0]


def summarise(rows: list[dict[str, Any]]) -> dict[str, Any]:
    correct, got, want = (sum(r["counts"][i] for r in rows) for i in range(3))
    return {
        "documents": len(rows),
        "correct": correct,
        "extracted": got,
        "expected": want,
        "precision": round(correct / got, 3) if got else 0.0,
        "recall": round(correct / want, 3) if want else 0.0,
        "f1": round(2 * correct / (got + want), 3) if got + want else 0.0,
        "unreadable_replies": sum(r["unreadable"] for r in rows),
    }


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--name", required=True, help="label for the results file")
    ap.add_argument("--model", default=MODEL)
    ap.add_argument("--adapter", type=Path)
    ap.add_argument("--splits", nargs="+", default=["heldout", "test2"])
    ap.add_argument("--files", nargs="+", default=["doc.pdf", "scan.pdf"])
    ap.add_argument("--limit", type=int, help="only the first N documents of each split")
    ap.add_argument("--max-new-tokens", type=int, default=400)
    ap.add_argument("--no-4bit", action="store_true")
    ap.add_argument("--out", type=Path, default=ROOT / "vlm" / "results")
    args = ap.parse_args()

    model, processor = load(args.model, args.adapter, four_bit=not args.no_4bit)
    rows = []
    started = time.time()
    for split in args.splits:
        folders = sorted(p.parent for p in (ROOT / "eval" / split).glob("*/truth.json"))[: args.limit]
        for folder in folders:
            truth = json.loads((folder / "truth.json").read_text(encoding="utf-8"))["fields"]
            for file in args.files:
                images = pages(folder / file)
                if not images:
                    continue
                merged: dict[str, Any] = {}
                replies, unreadable = [], 0
                for image in images:
                    reply = ask(model, processor, image, args.max_new_tokens)
                    replies.append(reply)
                    fields = parse_answer(reply)
                    unreadable += fields is None
                    merged = {**(fields or {}), **merged}
                counts = score_fields(merged, truth)
                rows.append({"split": split, "id": folder.name, "file": file, "counts": counts,
                             "unreadable": unreadable, "fields": merged, "replies": replies})  # fmt: skip
                print(
                    f"{split}/{folder.name}/{file}: {counts[0]} of {counts[2]} right, {counts[1]} given",
                    flush=True,
                )
    summary = {
        f"{split}/{file}": summarise([r for r in rows if r["split"] == split and r["file"] == file])
        for split in args.splits
        for file in args.files
        if any(r["split"] == split and r["file"] == file for r in rows)
    }
    summary["all"] = summarise(rows)
    args.out.mkdir(parents=True, exist_ok=True)
    data = {"name": args.name, "model": args.model, "adapter": bool(args.adapter),
            "minutes": round((time.time() - started) / 60, 1), "summary": summary, "documents": rows}  # fmt: skip
    text = json.dumps(data, ensure_ascii=False, indent=1)
    (args.out / f"{args.name}.json").write_text(text, encoding="utf-8", newline="\n")
    print(json.dumps(summary, indent=1))


if __name__ == "__main__":
    main()
