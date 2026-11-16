from dataclasses import asdict

from fastapi import APIRouter, Depends
from pydantic import BaseModel

from .. import security as sec
from .. import tenancy
from ..errors import Forbidden
from ..permissions import PROFILE_LABELS, ROLE_LABELS, describe, permissions_for
from ..plans import get_plan


class RegisterIn(BaseModel):
    email: str
    password: str
    full_name: str
    organization_name: str = ""


class LoginIn(BaseModel):
    email: str
    password: str
    org_id: int | None = None


class SwitchIn(BaseModel):
    org_id: int


class AcceptIn(BaseModel):
    token: str
    password: str
    full_name: str | None = None


def build_auth_router(engine, settings, auth) -> APIRouter:
    router = APIRouter(prefix="/auth", tags=["Connexion"])

    def token_response(user_id: int, org_id: int) -> dict:
        token = sec.create_access_token(user_id, org_id, settings.secret_key, settings.token_minutes)
        return {"access_token": token, "token_type": "bearer", "expires_in": settings.token_minutes * 60}

    @router.post("/register", status_code=201)
    def register(body: RegisterIn):
        r = tenancy.register(engine, body.email, body.password, body.full_name, body.organization_name)
        return token_response(r["user_id"], r["org_id"])

    @router.post("/login")
    def login(body: LoginIn):
        r = tenancy.authenticate(engine, body.email, body.password, body.org_id)
        return token_response(r["user_id"], r["org_id"])

    @router.post("/switch")
    def switch(body: SwitchIn, ctx=Depends(auth.context)):
        if ctx.user_id is None:
            raise Forbidden("Une clé d'API ne peut pas changer d'organisation.")
        if tenancy.get_membership(engine, ctx.user_id, body.org_id) is None:
            raise Forbidden("Vous n'êtes pas membre de cette organisation.")
        return token_response(ctx.user_id, body.org_id)

    @router.get("/me")
    def me(ctx=Depends(auth.context)):
        org = tenancy.get_org(engine, ctx.org_id)
        user = tenancy.user_profile(engine, ctx.user_id) if ctx.user_id else None
        return {
            "via": ctx.via,
            "user": {k: user[k] for k in ("id", "email", "full_name")} if user else None,
            "org": {"id": org["id"], "name": org["name"], "plan_key": org["plan"],
                    "plan": asdict(get_plan(org["plan"]))},
            "role": ctx.role, "profile": ctx.profile, "role_label": describe(ctx.role, ctx.profile),
            "permissions": sorted(permissions_for(ctx.role, ctx.profile)),
            "memberships": user["memberships"] if user else [],
            "labels": {"roles": ROLE_LABELS, "profiles": PROFILE_LABELS},
        }

    @router.get("/invitations/{token}")
    def invitation_info(token: str):
        return tenancy.get_invitation(engine, token)

    @router.post("/accept-invitation", status_code=201)
    def accept(body: AcceptIn):
        r = tenancy.accept_invitation(engine, body.token, body.password, body.full_name)
        return token_response(r["user_id"], r["org_id"])

    return router
