from datetime import timedelta

import pytest
from sqlalchemy.orm import Session

from src.demandia import security as sec
from src.demandia import tenancy
from src.demandia.errors import Conflict, Forbidden, Invalid, NotFound, Unauthorized


def make_org(engine, email="owner@acme.com", org="Acme"):
    return tenancy.register(engine, email, "motdepasse1", "Alice", org)


def test_register_creates_user_org_and_owner_membership(engine):
    r = make_org(engine)
    m = tenancy.get_membership(engine, r["user_id"], r["org_id"])
    assert m["role"] == "owner" and m["email"] == "owner@acme.com"
    assert tenancy.get_org(engine, r["org_id"])["plan"] == "gratuit"


def test_register_rejects_duplicates_and_bad_input(engine):
    make_org(engine)
    with pytest.raises(Conflict):
        tenancy.register(engine, "OWNER@acme.com", "motdepasse1", "Bob", "Autre")
    with pytest.raises(Invalid):
        tenancy.register(engine, "x@y.com", "court", "Bob", "Autre")
    with pytest.raises(Invalid):
        tenancy.register(engine, "x@y.com", "motdepasse1", "  ", "Autre")


def test_authenticate_good_and_bad_credentials(engine):
    r = make_org(engine)
    assert tenancy.authenticate(engine, "owner@acme.com", "motdepasse1")["org_id"] == r["org_id"]
    for email, pw in (("owner@acme.com", "faux"), ("inconnu@x.com", "motdepasse1")):
        with pytest.raises(Unauthorized, match="incorrect"):                 # même message : pas d'énumération
            tenancy.authenticate(engine, email, pw)


def test_invitation_creates_account_with_role_and_is_single_use(engine):
    r = make_org(engine)
    inv = tenancy.invite(engine, r["org_id"], r["user_id"], "Bob@Acme.com", "member", "acheteur", "owner")
    info = tenancy.get_invitation(engine, inv["token"])
    assert info["email"] == "bob@acme.com" and info["org_name"] == "Acme" and info["account_exists"] is False
    acc = tenancy.accept_invitation(engine, inv["token"], "motdepasse2", "Bob")
    m = tenancy.get_membership(engine, acc["user_id"], r["org_id"])
    assert (m["role"], m["profile"]) == ("member", "acheteur")
    with pytest.raises(NotFound):
        tenancy.accept_invitation(engine, inv["token"], "motdepasse2", "Bob")     # usage unique


def test_invitation_for_existing_user_requires_their_password(engine):
    a, b = make_org(engine), make_org(engine, "bob@beta.com", "Beta")
    inv = tenancy.invite(engine, a["org_id"], a["user_id"], "bob@beta.com", "member", "lecture", "owner")
    assert tenancy.get_invitation(engine, inv["token"])["account_exists"] is True
    with pytest.raises(Unauthorized):
        tenancy.accept_invitation(engine, inv["token"], "mauvais-mot-de-passe", None)
    tenancy.accept_invitation(engine, inv["token"], "motdepasse1", None)
    orgs = {m["org_id"] for m in tenancy.user_profile(engine, b["user_id"])["memberships"]}
    assert orgs == {a["org_id"], b["org_id"]}                                  # membre de deux organisations


def test_expired_revoked_and_unknown_invitations_are_refused(engine):
    r = make_org(engine)
    inv = tenancy.invite(engine, r["org_id"], r["user_id"], "bob@acme.com", "member", None, "owner")
    with Session(engine) as s:
        row = s.get(tenancy.Invitation, inv["id"])
        row.expires_at = sec.utcnow() - timedelta(days=1)
        s.commit()
    with pytest.raises(NotFound):
        tenancy.get_invitation(engine, inv["token"])
    inv2 = tenancy.invite(engine, r["org_id"], r["user_id"], "bob@acme.com", "member", None, "owner")
    tenancy.revoke_invitation(engine, r["org_id"], inv2["id"])
    with pytest.raises(NotFound):
        tenancy.accept_invitation(engine, inv2["token"], "motdepasse2", "Bob")
    with pytest.raises(NotFound):
        tenancy.get_invitation(engine, "jeton-qui-n-existe-pas")


def test_new_invitation_replaces_the_previous_one(engine):
    r = make_org(engine)
    first = tenancy.invite(engine, r["org_id"], r["user_id"], "bob@acme.com", "member", None, "owner")
    tenancy.invite(engine, r["org_id"], r["user_id"], "bob@acme.com", "member", None, "owner")
    with pytest.raises(NotFound):
        tenancy.get_invitation(engine, first["token"])
    assert [i["status"] for i in tenancy.list_invitations(engine, r["org_id"])] == ["en attente", "révoquée"]


def test_invitation_rules(engine):
    r = make_org(engine)
    with pytest.raises(Forbidden):                                              # un admin n'invite pas d'admin
        tenancy.invite(engine, r["org_id"], r["user_id"], "x@y.com", "admin", None, "admin")
    with pytest.raises(Invalid):
        tenancy.invite(engine, r["org_id"], r["user_id"], "x@y.com", "owner", None, "owner")
    with pytest.raises(Conflict):                                               # déjà membre
        tenancy.invite(engine, r["org_id"], r["user_id"], "owner@acme.com", "member", None, "owner")


def test_last_owner_cannot_be_demoted_or_removed(engine):
    r = make_org(engine)
    with pytest.raises(Conflict):
        tenancy.update_member(engine, r["org_id"], r["user_id"], "member", "lecture")
    with pytest.raises(Conflict):
        tenancy.remove_member(engine, r["org_id"], r["user_id"], "owner")
    inv = tenancy.invite(engine, r["org_id"], r["user_id"], "bob@acme.com", "member", "lecture", "owner")
    bob = tenancy.accept_invitation(engine, inv["token"], "motdepasse2", "Bob")
    tenancy.update_member(engine, r["org_id"], bob["user_id"], "owner", None)   # transfert possible
    tenancy.update_member(engine, r["org_id"], r["user_id"], "admin", None)     # ... puis rétrogradation
    with pytest.raises(Forbidden):
        tenancy.remove_member(engine, r["org_id"], bob["user_id"], "admin")     # un admin ne retire pas un owner


def test_api_key_lifecycle(engine):
    r = make_org(engine)
    k = tenancy.create_api_key(engine, r["org_id"], r["user_id"], "Boutique", "member", "lecture")
    assert k["key"].startswith("dk_")
    ctx = tenancy.authenticate_api_key(engine, k["key"])
    assert ctx["org_id"] == r["org_id"] and ctx["role"] == "member"
    listing = tenancy.list_api_keys(engine, r["org_id"])
    assert k["key"] not in str(listing) and listing[0]["last_used_at"] is not None       # clé jamais relisible
    tenancy.revoke_api_key(engine, r["org_id"], k["id"])
    with pytest.raises(Unauthorized):
        tenancy.authenticate_api_key(engine, k["key"])
    with pytest.raises(Unauthorized):
        tenancy.authenticate_api_key(engine, "dk_abcd1234_faux")
    with pytest.raises(Invalid):
        tenancy.create_api_key(engine, r["org_id"], r["user_id"], " ", "member", None)


def test_api_key_of_another_org_cannot_be_revoked(engine):
    a, b = make_org(engine), make_org(engine, "bob@beta.com", "Beta")
    k = tenancy.create_api_key(engine, a["org_id"], a["user_id"], "K", "member", None)
    with pytest.raises(NotFound):
        tenancy.revoke_api_key(engine, b["org_id"], k["id"])
