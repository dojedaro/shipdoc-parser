"""Fine-tune Qwen2-VL with QLoRA to read shipping fields from page images.

    python vlm/train.py --data vlm/data --out vlm/adapter        # about an hour on a free Colab T4

4-bit base model, LoRA adapters on the language layers only, loss on the answer tokens only.
"""

from __future__ import annotations

import argparse
import json
import time
from pathlib import Path
from typing import Any

import torch
from common import MODEL, load_image, message
from peft import LoraConfig, get_peft_model, prepare_model_for_kbit_training
from torch.utils.data import Dataset
from transformers import (
    AutoProcessor,
    BitsAndBytesConfig,
    Qwen2VLForConditionalGeneration,
    Trainer,
    TrainingArguments,
)


class Pages(Dataset):
    def __init__(self, folder: Path, split: str, limit: int | None = None) -> None:
        self.folder = folder
        lines = (folder / f"{split}.jsonl").read_text(encoding="utf-8").splitlines()
        self.rows = [json.loads(line) for line in lines][:limit]

    def __len__(self) -> int:
        return len(self.rows)

    def __getitem__(self, i: int) -> dict[str, Any]:
        return self.rows[i]


class Collator:
    """Builds one batch. Prompt and padding get label -100, so only the answer is learned."""

    def __init__(self, processor: Any, folder: Path) -> None:
        self.processor, self.folder = processor, folder

    def __call__(self, rows: list[dict[str, Any]]) -> dict[str, torch.Tensor]:
        images = [load_image(self.folder / r["image"]) for r in rows]
        answers = [json.dumps(r["fields"], ensure_ascii=False) for r in rows]
        template = self.processor.apply_chat_template
        full = [template(message(a), tokenize=False) for a in answers]
        batch = self.processor(text=full, images=images, padding=True, return_tensors="pt")
        labels = torch.full_like(batch["input_ids"], -100)
        for i, image in enumerate(images):
            prompt = template(message(), tokenize=False, add_generation_prompt=True)
            length = self.processor(text=[prompt], images=[image], return_tensors="pt")["input_ids"].shape[1]
            end = int(batch["attention_mask"][i].sum())  # right padding
            labels[i, length:end] = batch["input_ids"][i, length:end]
        batch["labels"] = labels
        return dict(batch)


def load_model(name: str, four_bit: bool) -> Any:
    if not four_bit:
        return Qwen2VLForConditionalGeneration.from_pretrained(name)
    config = BitsAndBytesConfig(
        load_in_4bit=True,
        bnb_4bit_quant_type="nf4",
        bnb_4bit_use_double_quant=True,
        bnb_4bit_compute_dtype=torch.float16,
    )
    model = Qwen2VLForConditionalGeneration.from_pretrained(
        name, quantization_config=config, device_map={"": 0}, dtype=torch.float16
    )
    return prepare_model_for_kbit_training(model, gradient_checkpointing_kwargs={"use_reentrant": False})


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--model", default=MODEL)
    ap.add_argument("--data", type=Path, default=Path("vlm/data"))
    ap.add_argument("--out", type=Path, default=Path("vlm/adapter"))
    ap.add_argument("--epochs", type=float, default=2)
    ap.add_argument("--max-steps", type=int, default=-1)
    ap.add_argument("--limit", type=int, help="use only the first N training pages")
    ap.add_argument("--accumulate", type=int, default=8, help="pages per weight update")
    ap.add_argument("--lr", type=float, default=1e-4)
    ap.add_argument("--no-4bit", action="store_true", help="for a CPU smoke test")
    args = ap.parse_args()

    processor = AutoProcessor.from_pretrained(args.model)
    processor.tokenizer.padding_side = "right"
    model = load_model(args.model, four_bit=not args.no_4bit)
    lora = LoraConfig(
        r=16,
        lora_alpha=32,
        lora_dropout=0.05,
        # Language layers only; the vision tower uses other module names and stays frozen.
        target_modules=["q_proj", "k_proj", "v_proj", "o_proj", "gate_proj", "up_proj", "down_proj"],
        task_type="CAUSAL_LM",
    )
    model = get_peft_model(model, lora)
    model.print_trainable_parameters()
    train = Pages(args.data, "train", args.limit)
    gpu = torch.cuda.is_available()
    settings = TrainingArguments(
        output_dir=str(args.out / "checkpoints"),
        num_train_epochs=args.epochs,
        max_steps=args.max_steps,
        per_device_train_batch_size=1,
        gradient_accumulation_steps=args.accumulate,
        learning_rate=args.lr,
        warmup_steps=8,
        lr_scheduler_type="cosine",
        logging_steps=5,
        save_strategy="epoch",
        save_total_limit=1,
        per_device_eval_batch_size=1,
        eval_strategy="epoch",
        fp16=gpu,
        use_cpu=not gpu,
        gradient_checkpointing=gpu,
        gradient_checkpointing_kwargs={"use_reentrant": False},
        remove_unused_columns=False,
        report_to=[],
        seed=7,
    )
    trainer = Trainer(
        model=model,
        args=settings,
        data_collator=Collator(processor, args.data),
        train_dataset=train,
        eval_dataset=Pages(args.data, "val", 40),
    )
    started = time.time()
    trainer.train()
    model.save_pretrained(args.out)
    processor.save_pretrained(args.out)
    log = {
        "model": args.model,
        "pages": len(train),
        "epochs": args.epochs,
        "lr": args.lr,
        "minutes": round((time.time() - started) / 60, 1),
        "gpu": torch.cuda.get_device_name(0) if gpu else "cpu",
        "peak_memory_gb": round(torch.cuda.max_memory_allocated() / 1e9, 2) if gpu else None,
        "history": trainer.state.log_history,
    }
    (args.out / "training.json").write_text(json.dumps(log, indent=1), encoding="utf-8")
    print(f"adapter saved to {args.out} after {log['minutes']} minutes")


if __name__ == "__main__":
    main()
