"""Load and run the locally trained complaint-category pipeline."""

from pathlib import Path

import joblib

from app.core.constants import CATEGORIES, LEGACY_CATEGORY_MAPPING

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
    model_category = str(model.classes_[best_index])
    category = LEGACY_CATEGORY_MAPPING.get(model_category, model_category)
    if category not in CATEGORIES:
        raise RuntimeError(
            f"Complaint classifier returned an unsupported category: {model_category}"
        )
    probability = float(probabilities[best_index])
    return category, probability
