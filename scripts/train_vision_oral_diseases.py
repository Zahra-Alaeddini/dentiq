#!/usr/bin/env python3
"""
Train an oral-disease image classifier on the public Kaggle dataset:
  https://www.kaggle.com/datasets/salmansajid05/oral-diseases

Expected folder layout after download+unzip:
  data/vision/oral-diseases/
    Calculus/
    Caries/
    Gingivitis/
    Ulcers/
    Tooth_Discoloration/   # or "Tooth Discoloration"
    Hypodontia/

Usage:
  # 1) Download dataset from Kaggle into data/vision/oral-diseases
  # 2) pip install torch torchvision timm pillow scikit-learn tqdm
  # 3) python scripts/train_vision_oral_diseases.py --data data/vision/oral-diseases --out models/oral-diseases

Exports:
  models/oral-diseases/model.pt
  models/oral-diseases/labels.json
  models/oral-diseases/meta.json
"""
from __future__ import annotations

import argparse
import json
import random
from pathlib import Path

class ImgDS:
    def __init__(self, items, tf):
        self.items = items
        self.tf = tf

    def __len__(self):
        return len(self.items)

    def __getitem__(self, i):
        from PIL import Image
        path, y = self.items[i]
        img = Image.open(path).convert("RGB")
        return self.tf(img), y

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", type=Path, required=True, help="Root folder with class subdirs")
    ap.add_argument("--out", type=Path, default=Path("models/oral-diseases"))
    ap.add_argument("--epochs", type=int, default=8)
    ap.add_argument("--bs", type=int, default=32)
    ap.add_argument("--lr", type=float, default=3e-4)
    ap.add_argument("--img-size", type=int, default=224)
    ap.add_argument("--val-ratio", type=float, default=0.15)
    ap.add_argument("--seed", type=int, default=42)
    args = ap.parse_args()

    try:
        import torch
        import torch.nn as nn
        from torch.utils.data import DataLoader, Dataset
        from torchvision import transforms
        from torchvision.models import mobilenet_v3_small, MobileNet_V3_Small_Weights
        from PIL import Image
        from tqdm import tqdm
    except ImportError as e:
        raise SystemExit(
            "Install: pip install torch torchvision pillow tqdm\n"
            f"Original: {e}"
        )

    random.seed(args.seed)
    torch.manual_seed(args.seed)

    # Collect class folders
    class_dirs = sorted([p for p in args.data.iterdir() if p.is_dir() and not p.name.startswith(".")])
    if len(class_dirs) < 2:
        raise SystemExit(f"Need class subfolders under {args.data}")

    labels = [d.name.replace(" ", "_") for d in class_dirs]
    label_to_idx = {l: i for i, l in enumerate(labels)}
    samples: list[tuple[Path, int]] = []
    for d, lab in zip(class_dirs, labels):
        for ext in ("*.jpg", "*.jpeg", "*.png", "*.JPG", "*.PNG", "*.webp"):
            for img in d.glob(ext):
                samples.append((img, label_to_idx[lab]))

    if len(samples) < 20:
        raise SystemExit(f"Too few images: {len(samples)}. Download the Kaggle dataset first.")

    random.shuffle(samples)
    n_val = max(1, int(len(samples) * args.val_ratio))
    val_samples = samples[:n_val]
    train_samples = samples[n_val:]
    print(f"Classes ({len(labels)}): {labels}")
    print(f"Train={len(train_samples)} Val={len(val_samples)}")

    train_tf = transforms.Compose([
        transforms.Resize((args.img_size, args.img_size)),
        transforms.RandomHorizontalFlip(),
        transforms.ColorJitter(0.1, 0.1, 0.1),
        transforms.ToTensor(),
        transforms.Normalize([0.485, 0.456, 0.406], [0.229, 0.224, 0.225]),
    ])
    val_tf = transforms.Compose([
        transforms.Resize((args.img_size, args.img_size)),
        transforms.ToTensor(),
        transforms.Normalize([0.485, 0.456, 0.406], [0.229, 0.224, 0.225]),
    ])

    train_loader = DataLoader(
        ImgDS(train_samples, train_tf),
        batch_size=args.bs,
        shuffle=True,
        num_workers=0,
    )
    val_loader = DataLoader(
        ImgDS(val_samples, val_tf),
        batch_size=args.bs,
        shuffle=False,
        num_workers=0,
    )

    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    weights = MobileNet_V3_Small_Weights.DEFAULT
    model = mobilenet_v3_small(weights=weights)
    model.classifier[3] = nn.Linear(model.classifier[3].in_features, len(labels))
    model = model.to(device)

    opt = torch.optim.AdamW(model.parameters(), lr=args.lr)
    crit = nn.CrossEntropyLoss()

    best_acc = 0.0
    args.out.mkdir(parents=True, exist_ok=True)

    for epoch in range(1, args.epochs + 1):
        model.train()
        total, correct, loss_sum = 0, 0, 0.0
        for x, y in tqdm(train_loader, desc=f"epoch {epoch} train"):
            x, y = x.to(device), y.to(device)
            opt.zero_grad()
            logits = model(x)
            loss = crit(logits, y)
            loss.backward()
            opt.step()
            loss_sum += loss.item() * x.size(0)
            pred = logits.argmax(1)
            correct += (pred == y).sum().item()
            total += x.size(0)
        train_acc = correct / max(total, 1)

        model.eval()
        v_total, v_correct = 0, 0
        with torch.no_grad():
            for x, y in val_loader:
                x, y = x.to(device), y.to(device)
                pred = model(x).argmax(1)
                v_correct += (pred == y).sum().item()
                v_total += x.size(0)
        val_acc = v_correct / max(v_total, 1)
        print(f"epoch {epoch}: train_acc={train_acc:.3f} val_acc={val_acc:.3f} loss={loss_sum/max(total,1):.4f}")

        if val_acc >= best_acc:
            best_acc = val_acc
            torch.save({"model": model.state_dict(), "labels": labels, "img_size": args.img_size}, args.out / "model.pt")

    (args.out / "labels.json").write_text(json.dumps(labels, indent=2), encoding="utf-8")
    meta = {
        "dataset": "oral-diseases (Kaggle salmansajid05)",
        "architecture": "mobilenet_v3_small",
        "num_classes": len(labels),
        "labels": labels,
        "img_size": args.img_size,
        "best_val_acc": best_acc,
        "map_to_kg": {
            "Calculus": "cond.calculus",
            "Caries": "cond.caries_moderate",
            "Gingivitis": "cond.gingivitis",
            "Ulcers": "cond.oral_ulcer",
            "Tooth_Discoloration": "cond.tooth_discoloration",
            "Tooth Discoloration": "cond.tooth_discoloration",
            "Hypodontia": "cond.hypodontia",
        },
    }
    (args.out / "meta.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")
    print(f"Best val_acc={best_acc:.3f} → {args.out}")


if __name__ == "__main__":
    main()
