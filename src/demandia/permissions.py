"""Qui peut faire quoi.

Rôles d'une organisation : propriétaire (owner), administrateur (admin), membre (member).
Un membre a un profil : acheteur (prévisions et commandes), commercial (segments clients et exports)
ou lecture (les deux).
"""
OWNER, ADMIN, MEMBER = "owner", "admin", "member"
ROLES = (OWNER, ADMIN, MEMBER)
PROFILES = ("acheteur", "commercial", "lecture")

ROLE_LABELS = {OWNER: "Propriétaire", ADMIN: "Administrateur", MEMBER: "Membre"}
PROFILE_LABELS = {"acheteur": "Acheteur", "commercial": "Responsable commercial", "lecture": "Lecture seule"}

_ANYONE = {"read_catalog", "read_forecast", "read_predictability", "read_quality"}
_BUYER = {"read_orders", "export_orders"}
_SALES = {"read_segments", "export_segments"}
_MANAGE = {"manage_data", "read_jobs", "manage_team", "manage_keys"}
_OWNER_ONLY = {"manage_roles", "manage_plan"}

ALL_ACTIONS = sorted(_ANYONE | _BUYER | _SALES | _MANAGE | _OWNER_ONLY)


def permissions_for(role: str, profile: str | None) -> set[str]:
    if role == OWNER:
        return set(ALL_ACTIONS)
    if role == ADMIN:
        return set(_ANYONE | _BUYER | _SALES | _MANAGE)
    perms = set(_ANYONE)
    if role == MEMBER:
        if profile in ("acheteur", "lecture"):
            perms |= _BUYER
        if profile in ("commercial", "lecture"):
            perms |= _SALES
    return perms


def can(role: str, profile: str | None, action: str) -> bool:
    return action in permissions_for(role, profile)


def describe(role: str, profile: str | None) -> str:
    if role == MEMBER:
        return f"{ROLE_LABELS[MEMBER]} ({PROFILE_LABELS.get(profile, 'lecture seule').lower()})"
    return ROLE_LABELS.get(role, role)
