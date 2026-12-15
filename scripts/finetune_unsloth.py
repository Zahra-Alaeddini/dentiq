#!/usr/bin/env python3
"""
Fine-tune a small instruct model on dental CDS ShareGPT data with Unsloth.

Requirements (GPU recommended):
  pip install "unsloth[colab-new] @ git+https://github.com/unslothai/unsloth.git"
  pip install --no-deps trl peft accelerate bitsandbytes

Usage:
  python scripts/finetune_unsloth.py \\
    --data data/training/finetune_sharegpt.json \\
    --out  models/dental-cds-lora \\
    --model unsloth/Qwen2.5-7B-Instruct-bnb-4bit \\
    --max-steps 60

After training, serve with vLLM / Ollama / text-generation-inference and set:
  LLM_PROVIDER=openai_compatible
  OPENAI_BASE_URL=http://localhost:8001/v1
  OPENAI_API_KEY=dummy
  LLM_MODEL=dental-cds
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path


def load_sharegpt(path: Path) -> list[dict]:
    data = json.loads(path.read_text(encoding="utf-8"))
    rows = []
    for item in data:
        conv = item.get("conversations") or []
        system = next((c["value"] for c in conv if c.get("from") == "system"), "")
        human = next((c["value"] for c in conv if c.get("from") == "human"), "")
        gpt = next((c["value"] for c in conv if c.get("from") == "gpt"), "")
        if not human or not gpt:
            continue
        text = (
            f"<|im_start|>system\n{system}<|im_end|>\n"
            f"<|im_start|>user\n{human}<|im_end|>\n"
            f"<|im_start|>assistant\n{gpt}<|im_end|>\n"
        )
        rows.append({"text": text})
    return rows


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", type=Path, default=Path("data/training/finetune_sharegpt.json"))
    ap.add_argument("--out", type=Path, default=Path("models/dental-cds-lora"))
    ap.add_argument("--model", default="unsloth/Qwen2.5-7B-Instruct-bnb-4bit")
    ap.add_argument("--max-steps", type=int, default=60)
    ap.add_argument("--lr", type=float, default=2e-4)
    ap.add_argument("--bs", type=int, default=2)
    ap.add_argument("--grad-accum", type=int, default=4)
    args = ap.parse_args()

    rows = load_sharegpt(args.data)
    if len(rows) < 3:
        raise SystemExit(f"Need more training rows; found {len(rows)}")
    print(f"Loaded {len(rows)} examples from {args.data}")

    try:
        from unsloth import FastLanguageModel
        from datasets import Dataset
        from trl import SFTTrainer
        from transformers import TrainingArguments
    except ImportError as e:
        raise SystemExit(
            "Unsloth stack not installed.\n"
            "  pip install 'unsloth[colab-new] @ git+https://github.com/unslothai/unsloth.git'\n"
            "  pip install --no-deps trl peft accelerate bitsandbytes datasets\n"
            f"Original error: {e}"
        )

    max_seq = 2048
    model, tokenizer = FastLanguageModel.from_pretrained(
        model_name=args.model,
        max_seq_length=max_seq,
        dtype=None,
        load_in_4bit=True,
    )
    model = FastLanguageModel.get_peft_model(
        model,
        r=16,
        target_modules=["q_proj", "k_proj", "v_proj", "o_proj", "gate_proj", "up_proj", "down_proj"],
        lora_alpha=16,
        lora_dropout=0,
        bias="none",
        use_gradient_checkpointing="unsloth",
        random_state=42,
    )

    ds = Dataset.from_list(rows)
    args.out.mkdir(parents=True, exist_ok=True)

    trainer = SFTTrainer(
        model=model,
        tokenizer=tokenizer,
        train_dataset=ds,
        dataset_text_field="text",
        max_seq_length=max_seq,
        packing=False,
        args=TrainingArguments(
            per_device_train_batch_size=args.bs,
            gradient_accumulation_steps=args.grad_accum,
            warmup_steps=5,
            max_steps=args.max_steps,
            learning_rate=args.lr,
            fp16=not FastLanguageModel.is_bfloat16_supported(),
            bf16=FastLanguageModel.is_bfloat16_supported(),
            logging_steps=5,
            output_dir=str(args.out),
            optim="adamw_8bit",
            seed=42,
            report_to="none",
        ),
    )
    trainer.train()
    model.save_pretrained(str(args.out))
    tokenizer.save_pretrained(str(args.out))
    print(f"Saved LoRA adapter → {args.out}")
    print("Next: merge/serve the adapter and point llm_service at your OpenAI-compatible endpoint.")


if __name__ == "__main__":
    main()
