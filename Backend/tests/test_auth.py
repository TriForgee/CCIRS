from datetime import datetime, timedelta, timezone

import jwt
import pytest

from app.core import auth
from app.core.auth import create_access_token, decode_access_token


def test_access_token_round_trip_preserves_identity_and_role():
    token = create_access_token({"sub": "42", "role": "student"})

    payload = decode_access_token(token)

    assert payload["sub"] == "42"
    assert payload["role"] == "student"
    assert payload["exp"] > datetime.now(timezone.utc).timestamp()


def test_expired_access_token_is_rejected():
    token = jwt.encode(
        {"sub": "42", "role": "student", "exp": datetime.now(timezone.utc) - timedelta(minutes=1)},
        auth.SECRET_KEY,
        algorithm=auth.ALGORITHM,
    )

    with pytest.raises(jwt.ExpiredSignatureError):
        decode_access_token(token)
