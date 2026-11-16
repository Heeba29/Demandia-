from datetime import datetime, timedelta, timezone

import jwt
import pytest

from src.demandia import security as sec
from src.demandia.errors import Invalid, Unauthorized

SECRET = "test-secret-test-secret-test-secret-32"


def test_password_hash_is_salted_and_verifiable():
    h1, h2 = sec.hash_password("motdepasse1"), sec.hash_password("motdepasse1")
    assert h1 != h2 and "motdepasse1" not in h1                      # sel aléatoire, jamais en clair
    assert sec.verify_password("motdepasse1", h1) and not sec.verify_password("autre", h1)
    assert not sec.verify_password("x", "format-invalide")


def test_password_and_email_rules():
    with pytest.raises(Invalid):
        sec.validate_password("court")
    sec.validate_password("assezlong")
    assert sec.normalize_email("  Alice@Acme.COM ") == "alice@acme.com"
    for bad in ("", "alice", "a@b", "@x.com"):
        with pytest.raises(Invalid):
            sec.normalize_email(bad)


def test_access_token_roundtrip_expiry_and_tampering():
    token = sec.create_access_token(7, 3, SECRET, minutes=5)
    claims = sec.decode_access_token(token, SECRET)
    assert claims["sub"] == "7" and claims["org"] == 3
    with pytest.raises(Unauthorized):
        sec.decode_access_token(token, "autre-secret-autre-secret-autre-secret")
    expired = jwt.encode({"sub": "1", "org": 1, "exp": datetime.now(timezone.utc) - timedelta(minutes=1)},
                         SECRET, algorithm="HS256")
    with pytest.raises(Unauthorized, match="expirée"):
        sec.decode_access_token(expired, SECRET)
    none_alg = jwt.encode({"sub": "1", "org": 1}, key="", algorithm="none")
    with pytest.raises(Unauthorized):                                # jeton non signé refusé
        sec.decode_access_token(none_alg, SECRET)


def test_api_keys_are_hashed_and_parsable():
    key, prefix, digest = sec.new_api_key()
    assert key.startswith("dk_") and prefix in key and key not in digest
    assert sec.split_api_key(key) == prefix and digest == sec.hash_token(key)
    assert sec.split_api_key("n'importe quoi") is None and sec.split_api_key("dk_") is None
