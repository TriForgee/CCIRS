"""Load and run the locally trained complaint-category pipeline."""

from pathlib import Path

import joblib


MODEL_PATH = Path(__file__).resolve().parents[2] / "artifacts" / "complaint_classifier.joblib"


def load_classifier(model_path: Path = MODEL_PATH):
    """Load a trusted scikit-learn pipeline artifact from disk."""
    if not model_path.is_file():
        raise RuntimeError(f"Complaint classifier artifact not found: {model_path}")

    model = joblib.load(model_path)
    if not callable(getattr(model, "predict_proba", None)):
        raise RuntimeError("Complaint classifier must support probability predictions")
    if not hasattr(model, "classes_"):
        raise RuntimeError("Complaint classifier does not expose its category labels")
    return model


def predict_category(model, description: str) -> tuple[str, float]:
    """Return the top predicted label and its model probability."""
    probabilities = model.predict_proba([description])[0]
    best_index = max(range(len(probabilities)), key=probabilities.__getitem__)
    category = str(model.classes_[best_index])
    probability = float(probabilities[best_index])
    return category, probability
