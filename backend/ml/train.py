"""Train the rejection-reason classifier and store it as plain NumPy weights.

Run from backend/:  python -m ml.train
scikit-learn is needed here only. The app loads the weights without it.
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
from sklearn.linear_model import LogisticRegression
from sklearn.model_selection import GridSearchCV, StratifiedKFold

from app.ml.embedder import get_embedder
from app.ml.grounds import spell_out

HERE = Path(__file__).parent
OUT = HERE.parent / "app" / "data" / "grounds_model.npz"


def load(name: str) -> tuple[list[str], list[str]]:
    rows = [ln.split("\t") for ln in (HERE / "data" / name).read_text("utf-8").splitlines() if ln]
    return [r[1] for r in rows], [r[0] for r in rows]


def main() -> None:
    texts, labels = load("train.tsv")
    x = get_embedder().encode([spell_out(t) for t in texts])
    # Regularisation is picked by cross-validation on the training file. dev.tsv and test.tsv are never read here.
    search = GridSearchCV(
        LogisticRegression(max_iter=3000, class_weight="balanced"),
        {"alpha": [1, 0.3, 0.1, 0.03, 0.01, 0.003]},
        scoring="neg_log_loss",
        cv=StratifiedKFold(5, shuffle=True, random_state=7),
    ).fit(x, labels)
    model = search.best_estimator_
    np.savez_compressed(
        OUT,
        coef=model.coef_.astype(np.float32),
        intercept=model.intercept_.astype(np.float32),
        classes=np.array(model.classes_.tolist()),
    )
    print(json.dumps({"examples": len(texts), "alpha": search.best_params_["alpha"],
                      "cv_log_loss": round(-search.best_score_, 3)}))


if __name__ == "__main__":
    main()
