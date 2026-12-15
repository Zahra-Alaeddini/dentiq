# Oral-disease vision weights

Train:

```bash
# Download https://www.kaggle.com/datasets/salmansajid05/oral-diseases
# Unzip so class folders sit under data/vision/oral-diseases/

pip install torch torchvision pillow tqdm
python scripts/train_vision_oral_diseases.py \
  --data data/vision/oral-diseases \
  --out models/oral-diseases \
  --epochs 8
```

This produces `model.pt`, `labels.json`, `meta.json`.
The backend `vision_service.py` auto-loads `models/oral-diseases/model.pt` when present.
