from dataclasses import asdict

from fastapi import APIRouter, Depends
from pydantic import BaseModel

from .. import tenancy
from ..emailer import invitation_email
from ..permissions import describe
from ..plans import get_org_plan, set_org_plan


class PlanChange(BaseModel):
    plan: str


class InviteIn(BaseModel):
    email: str
    role: str = "member"
    profile: str | None = None


class MemberUpdate(BaseModel):
    role: str | None = None
    profile: str | None = None


class KeyIn(BaseModel):
    name: str
    role: str = "member"
    profile: str | None = "lecture"


def build_org_router(engine, settings, auth, email_sender) -> APIRouter:
    router = APIRouter(prefix="/org", tags=["Organisation"])

    @router.get("")
    def org(ctx=Depends(auth.context)):
        o = tenancy.get_org(engine, ctx.org_id)
        return {"id": o["id"], "name": o["name"], "plan_key": o["plan"], **asdict(get_org_plan(engine, ctx.org_id))}

    @router.put("/plan")
    def change_plan(body: PlanChange, ctx=Depends(auth.requires("manage_plan"))):
        plan = set_org_plan(engine, ctx.org_id, body.plan)
        return {**asdict(plan), "note": "Lancez un recalcul (POST /recompute) pour appliquer les nouvelles limites."}

    # ---------- équipe ----------
    @router.get("/members")
    def members(ctx=Depends(auth.requires("manage_team"))):
        return tenancy.list_members(engine, ctx.org_id)

    @router.patch("/members/{user_id}")
    def update_member(user_id: int, body: MemberUpdate, ctx=Depends(auth.requires("manage_roles"))):
        tenancy.update_member(engine, ctx.org_id, user_id, body.role, body.profile)
        return {"status": "ok"}

    @router.delete("/members/{user_id}", status_code=204)
    def remove_member(user_id: int, ctx=Depends(auth.requires("manage_team"))):
        tenancy.remove_member(engine, ctx.org_id, user_id, ctx.role)

    # ---------- invitations ----------
    @router.get("/invitations")
    def invitations(ctx=Depends(auth.requires("manage_team"))):
        return tenancy.list_invitations(engine, ctx.org_id)

    @router.post("/invitations", status_code=201)
    def invite(body: InviteIn, ctx=Depends(auth.requires("manage_team"))):
        inv = tenancy.invite(engine, ctx.org_id, ctx.user_id, body.email, body.role, body.profile, ctx.role)
        url = f"{settings.app_url}/#/invitation/{inv['token']}"
        org = tenancy.get_org(engine, ctx.org_id)
        subject, text = invitation_email(org["name"], ctx.full_name or ctx.key_name or "Un administrateur",
                                         describe(inv["role"], inv["profile"]), url)
        sent = email_sender.send(inv["email"], subject, text)
        return {"id": inv["id"], "email": inv["email"], "role": inv["role"], "profile": inv["profile"],
                "expires_at": inv["expires_at"], "invite_url": url, "email_sent": sent}

    @router.delete("/invitations/{invitation_id}", status_code=204)
    def revoke_invitation(invitation_id: int, ctx=Depends(auth.requires("manage_team"))):
        tenancy.revoke_invitation(engine, ctx.org_id, invitation_id)

    # ---------- clés d'API ----------
    @router.get("/api-keys")
    def api_keys(ctx=Depends(auth.requires("manage_keys"))):
        return tenancy.list_api_keys(engine, ctx.org_id)

    @router.post("/api-keys", status_code=201)
    def create_key(body: KeyIn, ctx=Depends(auth.requires("manage_keys"))):
        k = tenancy.create_api_key(engine, ctx.org_id, ctx.user_id, body.name, body.role, body.profile)
        return {**k, "warning": "Copiez cette clé maintenant : elle ne sera plus jamais affichée."}

    @router.delete("/api-keys/{key_id}", status_code=204)
    def revoke_key(key_id: int, ctx=Depends(auth.requires("manage_keys"))):
        tenancy.revoke_api_key(engine, ctx.org_id, key_id)

    return router
