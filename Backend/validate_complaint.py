"""Validate a complaint JSON file against the API's Pydantic request schema."""

import argparse
import json
import sys
from pathlib import Path

from pydantic import ValidationError

from app.core.schemas import ComplaintCreate


def validate_json_file(path: Path) -> ComplaintCreate:
    """Read a JSON object and validate its category and description fields."""
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError("The JSON root must be an object.")
    return ComplaintCreate.model_validate(payload)


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Validate a complaint JSON file using the CCIRS API schema."
    )
    parser.add_argument("json_file", type=Path, help="Path to a complaint JSON file")
    args = parser.parse_args()

    try:
        complaint = validate_json_file(args.json_file)
    except (OSError, json.JSONDecodeError, ValidationError, ValueError) as error:
        print(f"Invalid complaint: {error}", file=sys.stderr)
        return 1

    print("Complaint JSON is valid.")
    print(f"Category: {complaint.category}")
    print(f"Description length: {len(complaint.description)} characters")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
