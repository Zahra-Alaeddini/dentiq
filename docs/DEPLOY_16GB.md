# Deploy on 16GB RAM (pre-investor)

## Recommended stack

| Component | Choice | RAM note |
|-----------|--------|----------|
| LLM | **Ollama** `qwen2.5:3b` or `llama3.2:3b` or `phi3:mini` | ~2–4 GB |
| Vision | MobileNet-V3-Small weights only at inference | ~100–300 MB |
| Postgres + Redis + MinIO + Next | Docker | ~2–3 GB |
| Training | **Do not train 7B+ on this machine while stack is up** | Train later on cloud GPU |

## Setup Ollama (Windows)

1. Install https://ollama.com
2. In PowerShell:
   ```powershell
   ollama pull qwen2.5:3b
   ollama run qwen2.5:3b "reply with ok"
   ```
3. `backend/.env`:
   ```
   LLM_PROVIDER=ollama
   OLLAMA_BASE_URL=http://host.docker.internal:11434
   OLLAMA_MODEL=qwen2.5:3b
   ```
4. `docker compose up --build`

If Ollama is not reachable from Docker, set `OLLAMA_BASE_URL=http://127.0.0.1:11434` and run backend **outside** Docker temporarily, or use `LLM_PROVIDER=rules`.

## Vision dataset (all 6 classes)

Use Kaggle **Oral Diseases** (Calculus, Caries, Gingivitis, Ulcers, Tooth Discoloration, Hypodontia).

Train **when idle** (close other apps):

```powershell
python scripts/train_vision_oral_diseases.py --data data/vision/oral-diseases --out models/oral-diseases --epochs 5 --bs 16
```

Small batch size (`--bs 16`) keeps RAM lower. Do **not** run Unsloth 7B fine-tune on 16GB while Docker is up — use cloud later.

## Literature

Europe PMC search is enabled by default (`LITERATURE_ENABLED=true`). Needs outbound HTTPS. No API key.

## After funding

- Fine-tune 7B–8B on GPU cloud with `scripts/finetune_unsloth.py`
- Train stronger vision (EfficientNet / YOLO) on multi-dataset mix
- Host Ollama or vLLM on dedicated GPU server
