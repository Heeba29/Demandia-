from tests.conftest import populate, signup


def bearer(token):
    return {"Authorization": f"Bearer {token}"}


def invite_and_join(client, mailbox, owner_headers, email, role, profile=None, name="Invité"):
    """Invite quelqu'un, simule le clic sur le lien reçu par e-mail et retourne ses en-têtes."""
    r = client.post("/org/invitations", headers=owner_headers, json={"email": email, "role": role, "profile": profile})
    assert r.status_code == 201, r.text
    token = r.json()["invite_url"].rsplit("/", 1)[1]
    assert mailbox.outbox[-1]["to"] == email and token in mailbox.outbox[-1]["body"]      # e-mail « envoyé »
    acc = client.post("/auth/accept-invitation", json={"token": token, "password": "motdepasse2", "full_name": name})
    assert acc.status_code == 201, acc.text
    return bearer(acc.json()["access_token"])


def test_register_login_me(client):
    headers, org_id = signup(client)
    me = client.get("/auth/me", headers=headers).json()
    assert me["user"]["email"] == "owner@acme.com" and me["role"] == "owner" and me["org"]["name"] == "Acme"
    assert me["org"]["plan"]["name"] == "Gratuit" and "manage_plan" in me["permissions"]
    r = client.post("/auth/login", json={"email": "OWNER@acme.com", "password": "motdepasse1"})
    assert r.status_code == 200 and r.json()["token_type"] == "bearer"


def test_bad_credentials_and_missing_token(client):
    signup(client)
    assert client.post("/auth/login", json={"email": "owner@acme.com", "password": "faux"}).status_code == 401
    assert client.post("/auth/login", json={"email": "x@x.com", "password": "motdepasse1"}).status_code == 401
    assert client.post("/auth/register", json={"email": "owner@acme.com", "password": "motdepasse1",
                                               "full_name": "A", "organization_name": "B"}).status_code == 409
    assert client.post("/auth/register", json={"email": "z@z.com", "password": "court", "full_name": "A",
                                               "organization_name": "B"}).status_code == 422
    for url in ("/org", "/products", "/orders", "/auth/me", "/org/members"):
        assert client.get(url).status_code == 401, url
    assert client.get("/products", headers=bearer("pas-un-jeton")).status_code == 401
    assert client.get("/health").json()["status"] == "ok"                       # route publique


def test_two_organisations_never_see_each_other_over_http(client, engine):
    ha, a = signup(client, "a@alpha.com", "Alpha")
    hb, b = signup(client, "b@beta.com", "Beta")
    populate(engine, a, n_products=40)
    populate(engine, b, n_products=10)
    assert client.get("/products", headers=ha, params={"limit": 500}).json()["total"] == 40
    assert client.get("/products", headers=hb, params={"limit": 500}).json()["total"] == 10
    client.patch("/products/P005", headers=ha, json={"lead_time_weeks": 8})
    assert client.get("/products", headers=hb, params={"search": "P005"}).json()["items"][0]["lead_time_weeks"] == 2
    assert client.get("/products", headers=hb, params={"search": "P030"}).json()["total"] == 0     # P030 n'existe que chez A
    assert client.patch("/products/P030", headers=hb, json={"lead_time_weeks": 1}).status_code == 404
    assert client.get("/org/members", headers=hb).json()[0]["email"] == "b@beta.com"
    assert len(client.get("/org/members", headers=ha).json()) == 1


def test_invitation_flow_and_role_matrix(client, engine, mailbox):
    owner, org = signup(client)
    populate(engine, org, n_products=20)
    assert client.put("/org/plan", headers=owner, json={"plan": "pro"}).status_code == 200
    assert client.post("/recompute", headers=owner).status_code == 202            # recalcul exécuté (file synchrone)

    buyer = invite_and_join(client, mailbox, owner, "buyer@acme.com", "member", "acheteur", "Bea")
    sales = invite_and_join(client, mailbox, owner, "sales@acme.com", "member", "commercial", "Sam")
    admin = invite_and_join(client, mailbox, owner, "admin@acme.com", "admin", None, "Adam")

    # Acheteur : prévisions et commandes, pas de segments
    assert client.get("/forecast/P005", headers=buyer).status_code == 200
    assert client.get("/orders", headers=buyer).status_code == 200
    assert client.get("/export/orders", headers=buyer).status_code == 200
    assert client.get("/segments/profile", headers=buyer).status_code == 403
    assert client.get("/export/segments", headers=buyer).status_code == 403
    # Commercial : segments et export, pas de commandes
    assert client.get("/segments/profile", headers=sales).status_code == 200
    assert client.get("/export/segments", headers=sales).status_code == 200
    assert client.get("/orders", headers=sales).status_code == 403
    assert client.get("/forecast/P005", headers=sales).status_code == 200
    # Aucun membre ne gère
    for h in (buyer, sales):
        assert client.post("/recompute", headers=h).status_code == 403
        assert client.patch("/products/P005", headers=h, json={"lead_time_weeks": 3}).status_code == 403
        assert client.post("/org/invitations", headers=h, json={"email": "z@z.com"}).status_code == 403
        assert client.get("/org/api-keys", headers=h).status_code == 403
        assert client.get("/jobs", headers=h).status_code == 403
    # Administrateur : gère les données et l'équipe, pas le plan ni les rôles
    assert client.patch("/products/P005", headers=admin, json={"lead_time_weeks": 3}).status_code == 200
    assert client.get("/jobs", headers=admin).status_code == 200
    assert client.post("/org/invitations", headers=admin, json={"email": "n@acme.com", "role": "member"}).status_code == 201
    assert client.post("/org/invitations", headers=admin, json={"email": "m@acme.com", "role": "admin"}).status_code == 403
    assert client.put("/org/plan", headers=admin, json={"plan": "gratuit"}).status_code == 403
    assert client.patch("/org/members/1", headers=admin, json={"role": "member"}).status_code == 403


def test_owner_manages_members_and_changes_apply_immediately(client, mailbox):
    owner, _ = signup(client)
    buyer = invite_and_join(client, mailbox, owner, "buyer@acme.com", "member", "acheteur")
    members = {m["email"]: m for m in client.get("/org/members", headers=owner).json()}
    uid = members["buyer@acme.com"]["user_id"]
    assert client.get("/jobs", headers=buyer).status_code == 403
    client.patch(f"/org/members/{uid}", headers=owner, json={"role": "admin"})
    assert client.get("/jobs", headers=buyer).status_code == 200                  # rôle relu à chaque requête
    assert client.delete(f"/org/members/{uid}", headers=owner).status_code == 204
    assert client.get("/jobs", headers=buyer).status_code == 401                  # accès retiré aussitôt
    owner_id = members["owner@acme.com"]["user_id"]
    assert client.delete(f"/org/members/{owner_id}", headers=owner).status_code == 409   # dernier propriétaire


def test_invitation_endpoints_public_info_and_revocation(client, mailbox):
    owner, _ = signup(client)
    r = client.post("/org/invitations", headers=owner, json={"email": "bob@acme.com", "role": "member", "profile": "commercial"})
    token = r.json()["invite_url"].rsplit("/", 1)[1]
    info = client.get(f"/auth/invitations/{token}").json()
    assert info["org_name"] == "Acme" and info["profile"] == "commercial"
    inv_id = client.get("/org/invitations", headers=owner).json()[0]["id"]
    assert client.delete(f"/org/invitations/{inv_id}", headers=owner).status_code == 204
    assert client.get(f"/auth/invitations/{token}").status_code == 404
    assert client.post("/auth/accept-invitation", json={"token": token, "password": "motdepasse2", "full_name": "B"}).status_code == 404
    assert client.post("/org/invitations", headers=owner, json={"email": "pas-un-mail", "role": "member"}).status_code == 422
    assert client.post("/org/invitations", headers=owner, json={"email": "x@y.com", "role": "owner"}).status_code == 422


def test_user_in_two_orgs_can_switch(client, mailbox):
    a, _ = signup(client, "a@alpha.com", "Alpha")
    b, org_b = signup(client, "b@beta.com", "Beta")
    r = client.post("/org/invitations", headers=a, json={"email": "b@beta.com", "role": "member", "profile": "lecture"})
    token = r.json()["invite_url"].rsplit("/", 1)[1]
    assert client.get(f"/auth/invitations/{token}").json()["account_exists"] is True
    acc = client.post("/auth/accept-invitation", json={"token": token, "password": "motdepasse1"})
    h = bearer(acc.json()["access_token"])
    me = client.get("/auth/me", headers=h).json()
    assert me["org"]["name"] == "Alpha" and me["role"] == "member" and len(me["memberships"]) == 2
    sw = client.post("/auth/switch", headers=h, json={"org_id": org_b})
    assert client.get("/auth/me", headers=bearer(sw.json()["access_token"])).json()["role"] == "owner"
    assert client.post("/auth/switch", headers=h, json={"org_id": 9999}).status_code == 403


def test_api_keys_authenticate_integrations(client, engine):
    owner, org = signup(client)
    populate(engine, org, n_products=10)
    r = client.post("/org/api-keys", headers=owner, json={"name": "Boutique", "role": "member", "profile": "lecture"})
    key = r.json()["key"]
    assert r.status_code == 201 and key.startswith("dk_") and "plus jamais" in r.json()["warning"]
    kh = {"X-API-Key": key}
    assert client.get("/products", headers=kh).json()["total"] == 10
    assert client.get("/auth/me", headers=kh).json()["via"] == "api_key"
    assert client.post("/recompute", headers=kh).status_code == 403                # clé en lecture seule
    assert key not in client.get("/org/api-keys", headers=owner).text              # jamais relisible
    assert client.get("/products", headers={"X-API-Key": "dk_abcd1234_faux"}).status_code == 401

    admin_key = client.post("/org/api-keys", headers=owner, json={"name": "Import auto", "role": "admin"}).json()
    csv = "Invoice,StockCode,Quantity,InvoiceDate,Price\n" + "\n".join(
        f"{1000 + i},A{i % 3},2,2010-01-{4 + i % 25:02d} 10:00,2.5" for i in range(120))
    r = client.post("/imports", headers={"X-API-Key": admin_key["key"]},
                    files={"file": ("ventes.csv", csv.encode(), "text/csv")})
    assert r.status_code == 202                                                    # import par clé d'API

    kid = client.get("/org/api-keys", headers=owner).json()[-1]["id"]
    assert client.delete(f"/org/api-keys/{kid}", headers=owner).status_code == 204
    assert client.get("/products", headers=kh).status_code == 401                  # clé révoquée


def test_api_key_cannot_reach_another_org(client, engine):
    ha, a = signup(client, "a@alpha.com", "Alpha")
    hb, b = signup(client, "b@beta.com", "Beta")
    populate(engine, a, n_products=12)
    populate(engine, b, n_products=3)
    key = client.post("/org/api-keys", headers=hb, json={"name": "k", "role": "member"}).json()["key"]
    assert client.get("/products", headers={"X-API-Key": key}).json()["total"] == 3
    kid = client.get("/org/api-keys", headers=hb).json()[0]["id"]
    assert client.delete(f"/org/api-keys/{kid}", headers=ha).status_code == 404    # A ne peut pas révoquer la clé de B
