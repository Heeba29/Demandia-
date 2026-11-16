"""Mots de passe, jetons de session (JWT), jetons d'invitation et clés d'API."""
import base64
import hashlib
import hmac
import re
import secrets
from datetime import datetime, timedelta, timezone

import jwt

from .errors import Invalid, Unauthorized

_SCRYPT = dict(n=2 ** 14, r=8, p=1, dklen=32)
_EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]{2,}$")
API_KEY_PREFIX = "dk_"


def utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


# ------------------------------------------------------------------ e-mail et mot de passe
def normalize_email(email: str) -> str:
    email = (email or "").strip().lower()
    if not _EMAIL.match(email):
        raise Invalid("Adresse e-mail invalide.")
    return email


def validate_password(password: str) -> None:
    if len(password or "") < 8:
        raise Invalid("Le mot de passe doit contenir au moins 8 caractères.")


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    digest = hashlib.scrypt(password.encode(), salt=salt, **_SCRYPT)
    return "scrypt$" + base64.b64encode(salt).decode() + "$" + base64.b64encode(digest).decode()


def verify_password(password: str, stored: str) -> bool:
    try:
        _, salt_b64, digest_b64 = stored.split("$")
        salt, expected = base64.b64decode(salt_b64), base64.b64decode(digest_b64)
    except ValueError:
        return False
    actual = hashlib.scrypt(password.encode(), salt=salt, **_SCRYPT)
    return hmac.compare_digest(actual, expected)


DUMMY_HASH = hash_password("mot-de-passe-factice")      # évite de révéler si un e-mail existe (temps de réponse)


# ------------------------------------------------------------------ jetons de session
def create_access_token(user_id: int, org_id: int, secret: str, minutes: int) -> str:
    now = datetime.now(timezone.utc)
    payload = {"sub": str(user_id), "org": org_id, "iat": now, "exp": now + timedelta(minutes=minutes)}
    return jwt.encode(payload, secret, algorithm="HS256")


def decode_access_token(token: str, secret: str) -> dict:
    try:
        return jwt.decode(token, secret, algorithms=["HS256"])
    except jwt.ExpiredSignatureError:
        raise Unauthorized("Session expirée : reconnectez-vous.")
    except jwt.PyJWTError:
        raise Unauthorized("Session invalide : reconnectez-vous.")


# ------------------------------------------------------------------ jetons aléatoires (invitations) et clés d'API
def new_token() -> str:
    return secrets.token_urlsafe(32)


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def new_api_key() -> tuple[str, str, str]:
    """Retourne (clé complète à montrer une seule fois, préfixe public, empreinte à stocker)."""
    prefix = secrets.token_hex(4)
    key = f"{API_KEY_PREFIX}{prefix}_{secrets.token_urlsafe(32)}"
    return key, prefix, hash_token(key)


def split_api_key(key: str) -> str | None:
    """Extrait le préfixe d'une clé « dk_<préfixe>_<secret> », ou None si le format est invalide."""
    if not key or not key.startswith(API_KEY_PREFIX):
        return None
    parts = key[len(API_KEY_PREFIX):].split("_", 1)
    return parts[0] if len(parts) == 2 and parts[0] else None
