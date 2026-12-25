"""Pure-Python inference engine for exported sklearn HistGradientBoostingRegressor."""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import List, Sequence


class PureTreeEnsemble:
    """Zero-dependency exact predictor for exported HalfSquaredError HGBR trees."""

    def __init__(self, payload: dict) -> None:
        self.base_prediction = float(payload["base_prediction"])
        self.n_features = int(payload["n_features"])
        # Each tree is a list of compact tuples/lists:
        #   leaf:  [1, value]
        #   split: [0, feature_idx, threshold, missing_go_to_left, left, right]
        self.trees: List[List[list]] = payload["trees"]

    @classmethod
    def from_json(cls, path: Path) -> "PureTreeEnsemble":
        return cls(json.loads(path.read_text(encoding="utf-8")))

    def predict(self, rows: Sequence[Sequence[float]]) -> List[float]:
        base = self.base_prediction
        trees = self.trees
        out: List[float] = []
        for row in rows:
            acc = base
            for tree in trees:
                idx = 0
                while True:
                    node = tree[idx]
                    if node[0]:
                        acc += node[1]
                        break
                    val = row[node[1]]
                    if math.isnan(val):
                        idx = node[4] if node[3] else node[5]
                    elif val <= node[2]:
                        idx = node[4]
                    else:
                        idx = node[5]
            out.append(acc)
        return out
