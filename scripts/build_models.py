"""Train the base model.  Run: python -m scripts.build_models"""
from pathlib import Path

import numpy as np

from backend.detection import model as ml

OUT = Path(__file__).resolve().parent.parent / "models"
OUT.mkdir(exist_ok=True)
x, y = ml.training_data()
ml.fit((x, y)).save_model(OUT / "base.json")  # the live model learns from every row
x, y, w = ml.thin(x, y)
np.savez_compressed(OUT / "train.npz", x=x, y=y, w=w)  # a smaller copy, reused when retraining
print("saved models/base.json and models/train.npz")
