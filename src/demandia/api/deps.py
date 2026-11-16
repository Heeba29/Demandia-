"""Authentification des requêtes : jeton de session (JWT) ou clé d'API, puis contrôle des droits."""
from dataclasses import dataclass

from fastapi import Depends, Request
from sqlalchemy import Engine

from ..config import Settings
from ..errors import Forbidden, Unauthorized
from ..permissions import can, describe
from .. import security as sec
from .. import tenancy


@dataclass
class AuthContext:
    org_id: int
    role: str
    profile: str | None
    via: str                       # "jwt" ou "api_key"
    user_id: int | None = None
    email: str | None = None
    full_name: str | None = None
    key_name: str | None = None


class Auth:
    def __init__(self, engine: Engine, settings: Settings):
        self.engine, self.settings = engine, settings

    def context(self, request: Request) -> AuthContext:
        api_key = request.headers.get("x-api-key")
        if api_key:
            k = tenancy.authenticate_api_key(self.engine, api_key)
            return AuthContext(org_id=k["org_id"], role=k["role"], profile=k["profile"], via="api_key",
                               key_name=k["name"])
        header = request.headers.get("authorization", "")
        if not header.lower().startswith("bearer "):
            raise Unauthorized("Connexion requise.")
        claims = sec.decode_access_token(header[7:].strip(), self.settings.secret_key)
        user_id, org_id = int(claims["sub"]), int(claims["org"])
        m = tenancy.get_membership(self.engine, user_id, org_id)       # rôle relu à chaque requête
        if m is None:
            raise Unauthorized("Accès retiré : reconnectez-vous.")
        return AuthContext(org_id=org_id, role=m["role"], profile=m["profile"], via="jwt", user_id=user_id,
                           email=m["email"], full_name=m["full_name"])

    def requires(self, action: str):
        def dependency(ctx: AuthContext = Depends(self.context)) -> AuthContext:
            if not can(ctx.role, ctx.profile, action):
                raise Forbidden(f"Votre rôle ({describe(ctx.role, ctx.profile)}) ne permet pas cette action.")
            return ctx
        return dependency
