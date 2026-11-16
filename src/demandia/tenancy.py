"""Organisations, utilisateurs, rôles, invitations et clés d'API."""
from datetime import datetime, timedelta

from sqlalchemy import Engine, ForeignKey, String, UniqueConstraint, func, select
from sqlalchemy.orm import Mapped, Session, mapped_column

from .db import Base
from .errors import Conflict, Forbidden, Invalid, NotFound, Unauthorized
from .permissions import ADMIN, MEMBER, OWNER, PROFILES, ROLES
from . import security as sec

INVITATION_DAYS = 7


class Organization(Base):
    __tablename__ = "organizations"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String)
    plan: Mapped[str] = mapped_column(String, default="gratuit")
    created_at: Mapped[datetime] = mapped_column(default=sec.utcnow)


class User(Base):
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(String, unique=True, index=True)
    password_hash: Mapped[str] = mapped_column(String)
    full_name: Mapped[str] = mapped_column(String)
    is_active: Mapped[bool] = mapped_column(default=True)
    created_at: Mapped[datetime] = mapped_column(default=sec.utcnow)


class Membership(Base):
    __tablename__ = "memberships"
    __table_args__ = (UniqueConstraint("org_id", "user_id"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    org_id: Mapped[int] = mapped_column(ForeignKey("organizations.id"), index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    role: Mapped[str] = mapped_column(String)
    profile: Mapped[str | None] = mapped_column(String, nullable=True)
    created_at: Mapped[datetime] = mapped_column(default=sec.utcnow)


class Invitation(Base):
    __tablename__ = "invitations"
    id: Mapped[int] = mapped_column(primary_key=True)
    org_id: Mapped[int] = mapped_column(ForeignKey("organizations.id"), index=True)
    email: Mapped[str] = mapped_column(String)
    role: Mapped[str] = mapped_column(String)
    profile: Mapped[str | None] = mapped_column(String, nullable=True)
    token_hash: Mapped[str] = mapped_column(String, unique=True)
    invited_by: Mapped[int | None] = mapped_column(nullable=True)
    created_at: Mapped[datetime] = mapped_column(default=sec.utcnow)
    expires_at: Mapped[datetime]
    accepted_at: Mapped[datetime | None] = mapped_column(nullable=True)
    revoked_at: Mapped[datetime | None] = mapped_column(nullable=True)


class ApiKey(Base):
    __tablename__ = "api_keys"
    id: Mapped[int] = mapped_column(primary_key=True)
    org_id: Mapped[int] = mapped_column(ForeignKey("organizations.id"), index=True)
    name: Mapped[str] = mapped_column(String)
    prefix: Mapped[str] = mapped_column(String, unique=True)
    key_hash: Mapped[str] = mapped_column(String)
    role: Mapped[str] = mapped_column(String)
    profile: Mapped[str | None] = mapped_column(String, nullable=True)
    created_by: Mapped[int | None] = mapped_column(nullable=True)
    created_at: Mapped[datetime] = mapped_column(default=sec.utcnow)
    last_used_at: Mapped[datetime | None] = mapped_column(nullable=True)
    revoked_at: Mapped[datetime | None] = mapped_column(nullable=True)


# ---------------------------------------------------------------- vérifications communes
def check_role(role: str, profile: str | None, allow_owner: bool = True) -> str | None:
    """Valide un rôle et un profil ; retourne le profil à enregistrer (None sauf pour un membre)."""
    allowed = ROLES if allow_owner else (ADMIN, MEMBER)
    if role not in allowed:
        raise Invalid(f"Rôle invalide. Valeurs possibles : {', '.join(allowed)}.")
    if role != MEMBER:
        return None
    profile = profile or "lecture"
    if profile not in PROFILES:
        raise Invalid(f"Profil invalide. Valeurs possibles : {', '.join(PROFILES)}.")
    return profile


def _count_owners(s: Session, org_id: int) -> int:
    return s.scalar(select(func.count()).select_from(Membership).where(
        Membership.org_id == org_id, Membership.role == OWNER))


# ---------------------------------------------------------------- inscription et connexion
def register(engine: Engine, email: str, password: str, full_name: str, org_name: str) -> dict:
    email = sec.normalize_email(email)
    sec.validate_password(password)
    full_name = (full_name or "").strip()
    if not full_name:
        raise Invalid("Le nom est obligatoire.")
    with Session(engine) as s:
        if s.scalar(select(User.id).where(User.email == email)):
            raise Conflict("Un compte existe déjà avec cette adresse e-mail.")
        org = Organization(name=(org_name or "").strip() or f"Organisation de {full_name}", plan="gratuit")
        user = User(email=email, password_hash=sec.hash_password(password), full_name=full_name)
        s.add_all([org, user])
        s.flush()
        s.add(Membership(org_id=org.id, user_id=user.id, role=OWNER))
        s.commit()
        return {"user_id": user.id, "org_id": org.id}


def authenticate(engine: Engine, email: str, password: str, org_id: int | None = None) -> dict:
    """Vérifie l'identité et choisit l'organisation (celle demandée, sinon la plus ancienne)."""
    email = (email or "").strip().lower()
    with Session(engine) as s:
        user = s.scalar(select(User).where(User.email == email))
        ok = sec.verify_password(password or "", user.password_hash if user else sec.DUMMY_HASH)
        if not (user and ok and user.is_active):
            raise Unauthorized("E-mail ou mot de passe incorrect.")
        q = select(Membership).where(Membership.user_id == user.id).order_by(Membership.created_at, Membership.id)
        memberships = s.scalars(q).all()
        if not memberships:
            raise Forbidden("Ce compte n'appartient à aucune organisation.")
        chosen = next((m for m in memberships if m.org_id == org_id), None) if org_id else memberships[0]
        if chosen is None:
            raise Forbidden("Vous n'êtes pas membre de cette organisation.")
        return {"user_id": user.id, "org_id": chosen.org_id}


def get_membership(engine: Engine, user_id: int, org_id: int) -> dict | None:
    with Session(engine) as s:
        row = s.execute(select(Membership, User).join(User, User.id == Membership.user_id).where(
            Membership.user_id == user_id, Membership.org_id == org_id)).first()
        if not row or not row[1].is_active:
            return None
        m, u = row
        return {"role": m.role, "profile": m.profile, "email": u.email, "full_name": u.full_name}


def user_profile(engine: Engine, user_id: int) -> dict:
    with Session(engine) as s:
        u = s.get(User, user_id)
        if not u:
            raise NotFound("Utilisateur introuvable.")
        rows = s.execute(select(Membership, Organization).join(Organization, Organization.id == Membership.org_id)
                         .where(Membership.user_id == user_id).order_by(Membership.created_at)).all()
        return {"id": u.id, "email": u.email, "full_name": u.full_name,
                "memberships": [{"org_id": o.id, "org_name": o.name, "role": m.role, "profile": m.profile}
                                for m, o in rows]}


# ---------------------------------------------------------------- organisation et plan
def get_org(engine: Engine, org_id: int) -> dict:
    with Session(engine) as s:
        o = s.get(Organization, org_id)
        if not o:
            raise NotFound("Organisation introuvable.")
        return {"id": o.id, "name": o.name, "plan": o.plan}


def set_org_plan_name(engine: Engine, org_id: int, plan_name: str) -> None:
    with Session(engine) as s:
        o = s.get(Organization, org_id)
        if not o:
            raise NotFound("Organisation introuvable.")
        o.plan = plan_name
        s.commit()


def list_org_ids(engine: Engine) -> list[int]:
    with Session(engine) as s:
        return list(s.scalars(select(Organization.id).order_by(Organization.id)))


# ---------------------------------------------------------------- équipe
def list_members(engine: Engine, org_id: int) -> list[dict]:
    with Session(engine) as s:
        rows = s.execute(select(Membership, User).join(User, User.id == Membership.user_id)
                         .where(Membership.org_id == org_id).order_by(Membership.created_at, Membership.id)).all()
        return [{"user_id": u.id, "email": u.email, "full_name": u.full_name, "role": m.role,
                 "profile": m.profile, "joined_at": m.created_at.isoformat()} for m, u in rows]


def update_member(engine: Engine, org_id: int, user_id: int, role: str | None, profile: str | None) -> None:
    with Session(engine) as s:
        m = s.scalar(select(Membership).where(Membership.org_id == org_id, Membership.user_id == user_id))
        if not m:
            raise NotFound("Ce membre n'existe pas dans votre organisation.")
        new_role = role or m.role
        new_profile = check_role(new_role, profile if profile else m.profile)
        if m.role == OWNER and new_role != OWNER and _count_owners(s, org_id) <= 1:
            raise Conflict("L'organisation doit garder au moins un propriétaire.")
        m.role, m.profile = new_role, new_profile
        s.commit()


def remove_member(engine: Engine, org_id: int, user_id: int, by_role: str) -> None:
    with Session(engine) as s:
        m = s.scalar(select(Membership).where(Membership.org_id == org_id, Membership.user_id == user_id))
        if not m:
            raise NotFound("Ce membre n'existe pas dans votre organisation.")
        if m.role == OWNER:
            if by_role != OWNER:
                raise Forbidden("Seul un propriétaire peut retirer un propriétaire.")
            if _count_owners(s, org_id) <= 1:
                raise Conflict("L'organisation doit garder au moins un propriétaire.")
        s.delete(m)
        s.commit()


# ---------------------------------------------------------------- invitations
def invite(engine: Engine, org_id: int, inviter_id: int | None, email: str, role: str,
           profile: str | None, inviter_role: str) -> dict:
    email = sec.normalize_email(email)
    profile = check_role(role, profile, allow_owner=False)
    if role == ADMIN and inviter_role != OWNER:
        raise Forbidden("Seul un propriétaire peut inviter un administrateur.")
    with Session(engine) as s:
        already = s.scalar(select(Membership.id).join(User, User.id == Membership.user_id).where(
            Membership.org_id == org_id, User.email == email))
        if already:
            raise Conflict("Cette personne fait déjà partie de votre organisation.")
        for old in s.scalars(select(Invitation).where(Invitation.org_id == org_id, Invitation.email == email,
                                                     Invitation.accepted_at.is_(None), Invitation.revoked_at.is_(None))):
            old.revoked_at = sec.utcnow()                    # une seule invitation active par adresse
        token = sec.new_token()
        inv = Invitation(org_id=org_id, email=email, role=role, profile=profile, token_hash=sec.hash_token(token),
                         invited_by=inviter_id, expires_at=sec.utcnow() + timedelta(days=INVITATION_DAYS))
        s.add(inv)
        s.commit()
        return {"id": inv.id, "email": email, "role": role, "profile": profile, "token": token,
                "expires_at": inv.expires_at.isoformat()}


def _active_invitation(s: Session, token: str) -> Invitation:
    inv = s.scalar(select(Invitation).where(Invitation.token_hash == sec.hash_token(token or "")))
    if not inv or inv.accepted_at or inv.revoked_at or inv.expires_at < sec.utcnow():
        raise NotFound("Invitation invalide ou expirée.")
    return inv


def get_invitation(engine: Engine, token: str) -> dict:
    with Session(engine) as s:
        inv = _active_invitation(s, token)
        org = s.get(Organization, inv.org_id)
        exists = s.scalar(select(User.id).where(User.email == inv.email)) is not None
        return {"email": inv.email, "org_name": org.name, "role": inv.role, "profile": inv.profile,
                "account_exists": exists}


def accept_invitation(engine: Engine, token: str, password: str, full_name: str | None) -> dict:
    with Session(engine) as s:
        inv = _active_invitation(s, token)
        user = s.scalar(select(User).where(User.email == inv.email))
        if user:
            if not sec.verify_password(password or "", user.password_hash):
                raise Unauthorized("Mot de passe incorrect pour le compte existant.")
        else:
            sec.validate_password(password)
            if not (full_name or "").strip():
                raise Invalid("Le nom est obligatoire.")
            user = User(email=inv.email, password_hash=sec.hash_password(password), full_name=full_name.strip())
            s.add(user)
            s.flush()
        if not s.scalar(select(Membership.id).where(Membership.org_id == inv.org_id, Membership.user_id == user.id)):
            s.add(Membership(org_id=inv.org_id, user_id=user.id, role=inv.role, profile=inv.profile))
        inv.accepted_at = sec.utcnow()
        s.commit()
        return {"user_id": user.id, "org_id": inv.org_id}


def list_invitations(engine: Engine, org_id: int) -> list[dict]:
    with Session(engine) as s:
        rows = s.scalars(select(Invitation).where(Invitation.org_id == org_id).order_by(Invitation.id.desc())).all()
        now = sec.utcnow()

        def status(i):
            return ("acceptée" if i.accepted_at else "révoquée" if i.revoked_at
                    else "expirée" if i.expires_at < now else "en attente")
        return [{"id": i.id, "email": i.email, "role": i.role, "profile": i.profile, "status": status(i),
                 "expires_at": i.expires_at.isoformat()} for i in rows]


def revoke_invitation(engine: Engine, org_id: int, invitation_id: int) -> None:
    with Session(engine) as s:
        inv = s.scalar(select(Invitation).where(Invitation.id == invitation_id, Invitation.org_id == org_id))
        if not inv:
            raise NotFound("Invitation introuvable.")
        if not inv.accepted_at:
            inv.revoked_at = sec.utcnow()
            s.commit()


# ---------------------------------------------------------------- clés d'API
def create_api_key(engine: Engine, org_id: int, user_id: int | None, name: str, role: str,
                   profile: str | None) -> dict:
    name = (name or "").strip()
    if not name:
        raise Invalid("Donnez un nom à la clé (ex. « Connecteur boutique »).")
    if role not in (ADMIN, MEMBER):
        raise Invalid("Une clé d'API a le rôle admin (peut importer) ou member (lecture).")
    profile = check_role(role, profile, allow_owner=False)
    key, prefix, key_hash = sec.new_api_key()
    with Session(engine) as s:
        k = ApiKey(org_id=org_id, name=name, prefix=prefix, key_hash=key_hash, role=role, profile=profile,
                   created_by=user_id)
        s.add(k)
        s.commit()
        return {"id": k.id, "name": name, "role": role, "profile": profile, "prefix": prefix, "key": key}


def list_api_keys(engine: Engine, org_id: int) -> list[dict]:
    with Session(engine) as s:
        rows = s.scalars(select(ApiKey).where(ApiKey.org_id == org_id).order_by(ApiKey.id.desc())).all()
        return [{"id": k.id, "name": k.name, "role": k.role, "profile": k.profile,
                 "preview": f"{sec.API_KEY_PREFIX}{k.prefix}_…", "created_at": k.created_at.isoformat(),
                 "last_used_at": k.last_used_at.isoformat() if k.last_used_at else None,
                 "revoked": k.revoked_at is not None} for k in rows]


def revoke_api_key(engine: Engine, org_id: int, key_id: int) -> None:
    with Session(engine) as s:
        k = s.scalar(select(ApiKey).where(ApiKey.id == key_id, ApiKey.org_id == org_id))
        if not k:
            raise NotFound("Clé introuvable.")
        k.revoked_at = k.revoked_at or sec.utcnow()
        s.commit()


def authenticate_api_key(engine: Engine, key: str) -> dict:
    import hmac
    prefix = sec.split_api_key(key)
    if not prefix:
        raise Unauthorized("Clé d'API invalide.")
    with Session(engine) as s:
        k = s.scalar(select(ApiKey).where(ApiKey.prefix == prefix))
        if not k or k.revoked_at or not hmac.compare_digest(k.key_hash, sec.hash_token(key)):
            raise Unauthorized("Clé d'API invalide ou révoquée.")
        now = sec.utcnow()
        if not k.last_used_at or now - k.last_used_at > timedelta(minutes=1):
            k.last_used_at = now
            s.commit()
        return {"org_id": k.org_id, "role": k.role, "profile": k.profile, "key_id": k.id, "name": k.name}
