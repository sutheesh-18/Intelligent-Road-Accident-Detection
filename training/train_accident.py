#!/usr/bin/env python
"""Train the 1D-CNN + LSTM accident model on windows built by prepare_dataset.py accident."""
import argparse
import sys
from datetime import datetime, timezone

import numpy as np
import torch
from sklearn.metrics import average_precision_score, precision_recall_curve
from torch import nn

from common import ROOT, binary_metrics, load_windows, seed_everything, write_metrics

sys.path.insert(0, str(ROOT / "backend"))
from app.ml.temporal_model import AccidentCNNLSTM, save_checkpoint  # noqa: E402


def predict(model, X, mean, std, batch=256):
    model.eval()
    out = []
    with torch.no_grad():
        for i in range(0, len(X), batch):
            xb = torch.from_numpy(((X[i:i + batch] - mean) / std).astype(np.float32))
            out.append(torch.sigmoid(model(xb)).numpy())
    return np.concatenate(out) if out else np.array([])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--epochs", type=int, default=60)
    ap.add_argument("--batch", type=int, default=64)
    ap.add_argument("--lr", type=float, default=1e-3)
    ap.add_argument("--patience", type=int, default=10)
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--out", default=str(ROOT / "ai_models/accident_detection/accident_cnn_lstm.pt"))
    ap.add_argument("--no-save-metrics", action="store_true", help="smoke tests: do not write ai_models/*/metrics.json")
    a = ap.parse_args()
    seed_everything(a.seed)
    Xtr, ytr, vtr = load_windows("train")
    Xva, yva, _ = load_windows("validation")
    Xte, yte, _ = load_windows("test")
    if ytr.sum() == 0 or ytr.sum() == len(ytr):
        sys.exit("training set needs both accident and normal windows")
    mean = Xtr.reshape(-1, Xtr.shape[-1]).mean(0)
    std = np.maximum(Xtr.reshape(-1, Xtr.shape[-1]).std(0), 1e-3)
    model = AccidentCNNLSTM()
    opt = torch.optim.AdamW(model.parameters(), lr=a.lr, weight_decay=1e-4)
    pos_w = torch.tensor((len(ytr) - ytr.sum()) / max(1, ytr.sum()), dtype=torch.float32)
    loss_fn = nn.BCEWithLogitsLoss(pos_weight=pos_w)
    best_score, best_state, bad = -1.0, None, 0
    for ep in range(1, a.epochs + 1):
        model.train()
        perm = np.random.permutation(len(Xtr))
        tot = 0.0
        for i in range(0, len(perm), a.batch):
            idx = perm[i:i + a.batch]
            xb = torch.from_numpy(((Xtr[idx] - mean) / std).astype(np.float32))
            # augmentation: gaussian jitter, random 1-step time shift, random feature dropout
            xb = xb + 0.05 * torch.randn_like(xb)
            if np.random.rand() < 0.3:
                xb = torch.roll(xb, shifts=int(np.random.choice([-1, 1])), dims=1)
            xb = xb * (torch.rand(xb.shape[0], 1, xb.shape[2]) > 0.05).float()
            yb = torch.from_numpy(ytr[idx].astype(np.float32))
            opt.zero_grad()
            loss = loss_fn(model(xb), yb)
            loss.backward()
            opt.step()
            tot += float(loss) * len(idx)
        pv = predict(model, Xva, mean, std)
        score = average_precision_score(yva, pv) if len(set(yva.tolist())) == 2 else -float(np.mean((pv - yva) ** 2))
        print(f"epoch {ep:3d}  train_loss {tot / len(perm):.4f}  val_AP {score:.4f}")
        if score > best_score:
            best_score, bad = score, 0
            best_state = {k: v.clone() for k, v in model.state_dict().items()}
        else:
            bad += 1
            if bad >= a.patience:
                print("early stopping")
                break
    model.load_state_dict(best_state)
    pv = predict(model, Xva, mean, std)
    thr = 0.5
    if len(set(yva.tolist())) == 2:
        p, r, t = precision_recall_curve(yva, pv)
        f1 = 2 * p[:-1] * r[:-1] / np.maximum(p[:-1] + r[:-1], 1e-9)
        thr = float(t[int(np.argmax(f1))])
    pt = predict(model, Xte, mean, std)
    test = binary_metrics(yte, pt, thr)
    base = binary_metrics(yte, Xte[:, -1, 15], 0.55)   # rule-score baseline on the same test windows
    meta = {"version": datetime.now(timezone.utc).strftime("cnnlstm-%Y%m%d-%H%M"), "threshold": thr,
            "train_windows": int(len(ytr)), "train_positive": int(ytr.sum()), "train_videos": int(len(set(vtr.tolist()))),
            "epochs_run": ep, "seed": a.seed, "torch": str(torch.__version__)}
    save_checkpoint(__import__("pathlib").Path(a.out), model, mean, std, meta)
    print(f"model saved to {a.out}\nTEST @thr={thr:.3f}: P={test['precision']:.3f} R={test['recall']:.3f} F1={test['f1']:.3f}")
    print(f"rule-only baseline: P={base['precision']:.3f} R={base['recall']:.3f} F1={base['f1']:.3f}")
    if not a.no_save_metrics:
        write_metrics("accident", {"model": meta, "test": test, "rule_baseline_test": base,
                                   "note": "Test split is video-disjoint from training. Numbers apply only to the data used."})


if __name__ == "__main__":
    main()
