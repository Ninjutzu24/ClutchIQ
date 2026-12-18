"""Round win-probability model: the "engine evaluation" of ClutchIQ.

Every round is replayed as a sequence of states (round start, after every kill,
plant and defuse). For each state we know who eventually won the round, so a
gradient-boosted classifier learns P(attackers win | state). Like a chess
engine's evaluation bar, the change in this probability caused by one action
tells us how good or bad that action was.
"""
from __future__ import annotations

import glob
import json
import pickle
import random

import numpy as np

from . import data

ROUND_TIME = 100.0   # seconds of action after the barrier drops
SPIKE_TIME = 45.0    # seconds from plant to detonation

FEATURES = [
    "att_alive", "def_alive", "alive_diff", "planted", "time_left",
    "att_loadout", "def_loadout", "loadout_ratio", "map_att_bias",
]

_MODEL = None
_MAP_BIAS: dict[str, float] = {}


def attacker_team(rnd) -> str | None:
    for tid, side in rnd["sides"].items():
        if side == "attacker":
            return tid
    return None


def round_states(rnd, map_name: str):
    """Yield (event_index, feature_dict) for the state at round start (-1) and after each event."""
    att = attacker_team(rnd)
    if att is None:
        return
    alive = {pid: True for pid in rnd["players"]}
    planted_at = None
    defused = False

    def feats(t):
        a_alive = [p for p, ok in alive.items() if ok and rnd["players"][p]["team"] == att]
        d_alive = [p for p, ok in alive.items() if ok and rnd["players"][p]["team"] != att]
        a_load = sum(rnd["players"][p]["loadout"] or 0 for p in a_alive) / 1000.0
        d_load = sum(rnd["players"][p]["loadout"] or 0 for p in d_alive) / 1000.0
        if planted_at is None:
            tl = max(ROUND_TIME - t, 0.0)
        else:
            tl = max(SPIKE_TIME - (t - planted_at), 0.0)
        return {
            "att_alive": len(a_alive), "def_alive": len(d_alive),
            "alive_diff": len(a_alive) - len(d_alive),
            "planted": 1.0 if planted_at is not None else 0.0,
            "time_left": tl, "att_loadout": a_load, "def_loadout": d_load,
            "loadout_ratio": (a_load + 0.5) / (d_load + 0.5),
            "map_att_bias": _MAP_BIAS.get(map_name, 0.5),
        }

    yield -1, feats(0.0)
    for i, ev in enumerate(rnd["events"]):
        if ev["type"] == "kill":
            if ev["victim"] in alive:
                alive[ev["victim"]] = False
        elif ev["type"] == "plant":
            planted_at = ev["t"]
        elif ev["type"] == "defuse":
            defused = True
        elif ev["type"] == "explode":
            continue
        if defused:
            yield i, None  # terminal: defenders won
            return
        yield i, feats(ev["t"])


def iter_cached_series():
    for p in sorted(glob.glob(str(data.CACHE_DIR / "val" / "*.json"))):
        with open(p, encoding="utf-8") as f:
            yield json.load(f)


def _vec(f):
    return [f[k] for k in FEATURES]


def train_and_save(seed: int = 7):
    from sklearn.ensemble import HistGradientBoostingClassifier
    from sklearn.metrics import brier_score_loss, log_loss, roc_auc_score

    series = list(iter_cached_series())
    if not series:
        raise SystemExit("No cached series. Run: python -m clutchiq.build")
    # map attack bias (share of rounds won by attackers per map)
    wins, tot = {}, {}
    for s in series:
        for g in s["games"]:
            for r in g["rounds"]:
                att = attacker_team(r)
                if att is None:
                    continue
                tot[g["map"]] = tot.get(g["map"], 0) + 1
                wins[g["map"]] = wins.get(g["map"], 0) + (r["winner"] == att)
    global _MAP_BIAS
    _MAP_BIAS = {m: (wins[m] + 25) / (tot[m] + 50) for m in tot}

    random.Random(seed).shuffle(series)
    n_test = max(1, len(series) // 8)
    splits = {"test": series[:n_test], "train": series[n_test:]}
    xy = {}
    for name, part in splits.items():
        X, y = [], []
        for s in part:
            for g in s["games"]:
                for r in g["rounds"]:
                    att = attacker_team(r)
                    if att is None or r["winner"] is None:
                        continue
                    label = 1 if r["winner"] == att else 0
                    for _, f in round_states(r, g["map"]):
                        if f is None:
                            continue
                        X.append(_vec(f))
                        y.append(label)
        xy[name] = (np.array(X, dtype=float), np.array(y))
    Xtr, ytr = xy["train"]
    Xte, yte = xy["test"]
    mono = [1, -1, 1, 1, -1, 1, -1, 1, 1]  # att_alive+, def_alive-, diff+, planted+, time_left-, ...
    model = HistGradientBoostingClassifier(
        max_iter=300, learning_rate=0.06, max_leaf_nodes=31, l2_regularization=1.0,
        monotonic_cst=mono, random_state=seed,
    )
    model.fit(Xtr, ytr)
    p = model.predict_proba(Xte)[:, 1]
    metrics = {
        "train_states": int(len(ytr)), "test_states": int(len(yte)),
        "series": len(series),
        "log_loss": round(float(log_loss(yte, p)), 4),
        "brier": round(float(brier_score_loss(yte, p)), 4),
        "auc": round(float(roc_auc_score(yte, p)), 4),
        "baseline_log_loss": round(float(log_loss(yte, np.full_like(p, ytr.mean()))), 4),
    }
    # calibration table for the README / methodology
    bins = np.linspace(0, 1, 11)
    calib = []
    for lo, hi in zip(bins[:-1], bins[1:]):
        m = (p >= lo) & (p < hi)
        if m.sum() > 50:
            calib.append([round(float(lo), 1), round(float(p[m].mean()), 3), round(float(yte[m].mean()), 3), int(m.sum())])
    metrics["calibration"] = calib
    data.CACHE_DIR.mkdir(parents=True, exist_ok=True)
    with open(data.CACHE_DIR / "model.pkl", "wb") as f:
        pickle.dump({"model": model, "map_bias": _MAP_BIAS, "metrics": metrics}, f)
    print("Win-probability model:", json.dumps({k: v for k, v in metrics.items() if k != "calibration"}))
    return metrics


def load():
    global _MODEL, _MAP_BIAS
    if _MODEL is None:
        path = data.CACHE_DIR / "model.pkl"
        if not path.exists():
            raise SystemExit("Model not trained. Run: python -m clutchiq.build")
        with open(path, "rb") as f:
            blob = pickle.load(f)
        _MODEL, _MAP_BIAS = blob["model"], blob["map_bias"]
        _MODEL.metrics_ = blob["metrics"]
    return _MODEL


def predict(feature_dicts):
    m = load()
    X = np.array([_vec(f) for f in feature_dicts], dtype=float)
    return m.predict_proba(X)[:, 1]
