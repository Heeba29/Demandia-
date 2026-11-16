import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { vi } from "vitest";
import App from "./App.jsx";

const FREE = { name: "Gratuit", max_products: 100, max_horizon_weeks: 4, segmentation: false, order_proposals: false, export: false };
const PRO = { name: "Pro", max_products: 10000, max_horizon_weeks: 12, segmentation: true, order_proposals: true, export: true };

const BASE = ["read_catalog", "read_forecast", "read_predictability", "read_quality"];
const PERMS = {
  owner: [...BASE, "read_orders", "export_orders", "read_segments", "export_segments", "manage_data", "read_jobs", "manage_team", "manage_keys", "manage_roles", "manage_plan"],
  acheteur: [...BASE, "read_orders", "export_orders"],
  commercial: [...BASE, "read_segments", "export_segments"],
};
const ROLE_LABELS = { owner: "Propriétaire", acheteur: "Membre (acheteur)", commercial: "Membre (responsable commercial)" };

const PRODUCTS = [
  { sku: "A1", description: "MUG ROUGE", lead_time_weeks: 2, service_level: 0.95 },
  { sku: "B2", description: "LAMPE", lead_time_weeks: 3, service_level: 0.99 },
];
const ORDER = {
  sku: "A1", description: "MUG ROUGE", status: "Urgent", order_qty: 120, reorder_point: 80, safety_stock: 20, position: 30,
  on_hand: 30, on_order: 0, lead_time_weeks: 2, service_level: 0.95, z: 1.645, sigma: 10.2, mean_demand: 30,
  lead_exceeds_horizon: false, formula_safety_stock: "1.645 × 10.2 × √2 = 24", formula_reorder_point: "30.0 × 2 + 24 = 84",
};
const week = (i) => new Date(Date.UTC(2011, 9, 3 + 7 * i)).toISOString();

function me(role, plan) {
  return {
    via: "jwt", user: { id: 1, email: "alice@acme.com", full_name: "Alice Martin" },
    org: { id: 7, name: "Acme", plan_key: plan.name.toLowerCase(), plan },
    role: role === "owner" ? "owner" : "member", profile: role === "owner" ? null : role, role_label: ROLE_LABELS[role],
    permissions: PERMS[role], memberships: [{ org_id: 7, org_name: "Acme", role: "owner", profile: null }],
  };
}

function makeFetch({ role = "owner", plan = FREE, calls = [] } = {}) {
  const respond = (status, data) => ({
    ok: status < 400, status, statusText: "x", json: async () => data, blob: async () => new Blob(["csv"]),
  });
  return vi.fn(async (url, opts = {}) => {
    const u = new URL(url, "http://localhost");
    const path = u.pathname.replace(/^\/api/, "");
    const method = opts.method || "GET";
    calls.push({ method, path, body: opts.body, headers: opts.headers });
    const authed = Boolean(opts.headers?.Authorization);
    if (path === "/auth/login") {
      const b = JSON.parse(opts.body);
      return b.password === "bon-mot-de-passe" ? respond(200, { access_token: "tok" }) : respond(401, { detail: "E-mail ou mot de passe incorrect." });
    }
    if (path === "/auth/register") return respond(201, { access_token: "tok" });
    if (path === "/auth/accept-invitation") return respond(201, { access_token: "tok" });
    if (path === "/auth/invitations/jeton") return respond(200, { email: "bob@acme.com", org_name: "Acme", role: "member", profile: "acheteur", account_exists: false });
    if (!authed) return respond(401, { detail: "Connexion requise." });
    if (path === "/auth/me") return respond(200, me(role, plan));
    if (path === "/quality") return respond(404, { detail: "Aucun import effectué pour l'instant." });
    if (path === "/jobs") return respond(200, []);
    if (path === "/products" && method === "GET") return respond(200, { total: 2, items: PRODUCTS });
    if (path.startsWith("/products/") && method === "PATCH") return respond(200, PRODUCTS[0]);
    if (path.startsWith("/forecast/"))
      return respond(200, {
        sku: "A1", description: "MUG ROUGE", plan: plan.name, horizon_weeks: 4, model: "moyenne mobile", sigma: 10,
        predictability: { label: "Prévisible", wape: 0.18, category: "smooth", adi: 1, cv2: 0.1 },
        history: [0, 1, 2].map((i) => ({ week: week(i), quantity: 20 + i })),
        forecast: [3, 4, 5, 6].map((i) => ({ week: week(i), forecast: 25, lower: 12, upper: 38 })),
      });
    if (path === "/orders")
      return plan.order_proposals
        ? respond(200, { total: 2, status_counts: { Urgent: 1, OK: 1 }, items: [ORDER, { ...ORDER, sku: "B2", description: "LAMPE", status: "OK", order_qty: 0 }] })
        : respond(403, { detail: "Les propositions de commande ne sont pas incluses dans le plan Gratuit. Passez au plan Pro pour y accéder." });
    if (path === "/segments/profile")
      return plan.segmentation
        ? respond(200, [{ segment: "Champions", clients: 120, recence_moy_jours: 20, frequence_moy: 19, montant_moy: 10500, montant_total: 1260000, part_du_ca_pct: 74, action: "Récompenser" },
                        { segment: "Inactifs", clients: 300, recence_moy_jours: 400, frequence_moy: 1.4, montant_moy: 300, montant_total: 90000, part_du_ca_pct: 26, action: "Réactiver" }])
        : respond(403, { detail: "La segmentation clients n'est pas incluse dans le plan Gratuit. Passez au plan Pro pour y accéder." });
    if (path === "/predictability/summary")
      return respond(200, { total: 3, labels: { "Prévisible": 2, "Moyennement prévisible": 0, "Peu prévisible": 1, "Historique insuffisant": 0 },
        categories: { Lisse: 2, Erratique: 0, Intermittente: 0, "Par à-coups": 1 }, thresholds: { adi: 1.32, cv2: 0.49 },
        points: [{ sku: "A1", adi: 1, cv2: 0.1, label: "Prévisible" }, { sku: "B2", adi: 3, cv2: 1.2, label: "Peu prévisible" }] });
    if (path === "/predictability")
      return respond(200, { total: 1, items: [{ sku: "A1", description: "MUG ROUGE", label: "Prévisible", category: "smooth", wape: 0.18, mase: 0.7, weeks: 60, adi: 1, cv2: 0.1 }] });
    if (path === "/stock" && method === "GET")
      return respond(200, { total: 2, renseignes: 1, produits: 2, items: [{ sku: "A1", description: "MUG ROUGE", on_hand: 12, on_order: 0 }, { sku: "B2", description: "LAMPE", on_hand: null, on_order: null }] });
    if (path.startsWith("/stock/") && method === "PUT") return respond(200, { sku: "A1", commandes_recalculees: 2 });
    if (path === "/org/members")
      return respond(200, [{ user_id: 1, email: "alice@acme.com", full_name: "Alice Martin", role: "owner", profile: null },
                           { user_id: 2, email: "bob@acme.com", full_name: "Bob Durand", role: "member", profile: "acheteur" }]);
    if (path === "/org/invitations" && method === "GET") return respond(200, []);
    if (path === "/org/invitations" && method === "POST")
      return respond(201, { id: 5, email: "nina@acme.com", role: "member", profile: "commercial", invite_url: "http://localhost:5173/#/invitation/abc123", email_sent: false, expires_at: "2030-01-01" });
    if (path === "/org/api-keys" && method === "GET") return respond(200, []);
    if (path === "/org/api-keys" && method === "POST")
      return respond(201, { id: 3, name: "Boutique", role: "member", key: "dk_abcd1234_SECRET-KEY-VALUE", warning: "Copiez cette clé maintenant : elle ne sera plus jamais affichée." });
    if (path === "/org/plan" || path === "/recompute") return respond(200, {});
    return respond(404, { detail: `route inconnue ${path}` });
  });
}

function open(hash, opts = {}) {
  window.location.hash = hash;
  if (opts.token !== false) localStorage.setItem("demandia_token", "tok");
  globalThis.fetch = makeFetch(opts);
  return render(<App />);
}

beforeEach(() => localStorage.clear());

describe("Connexion", () => {
  test("sans session : écran de connexion, aucune donnée chargée", async () => {
    open("#/accueil", { token: false });
    expect((await screen.findAllByText("Se connecter")).length).toBeGreaterThan(0);
    expect(screen.queryByText(/Votre parcours/)).toBeNull();
  });

  test("connexion : le jeton est enregistré puis envoyé aux requêtes suivantes", async () => {
    const calls = [];
    const { container } = open("#/accueil", { token: false, calls });
    await screen.findAllByText("Se connecter");
    fireEvent.change(screen.getByLabelText(/Adresse e-mail/), { target: { value: "alice@acme.com" } });
    fireEvent.change(screen.getByLabelText(/Mot de passe/), { target: { value: "bon-mot-de-passe" } });
    fireEvent.submit(container.querySelector("form"));
    expect(await screen.findByText(/Votre parcours/)).toBeTruthy();
    expect(localStorage.getItem("demandia_token")).toBe("tok");
    expect(calls.find((c) => c.path === "/auth/me").headers.Authorization).toBe("Bearer tok");
  });

  test("mot de passe incorrect : message clair, pas de session", async () => {
    const { container } = open("#/accueil", { token: false });
    await screen.findAllByText("Se connecter");
    fireEvent.change(screen.getByLabelText(/Adresse e-mail/), { target: { value: "alice@acme.com" } });
    fireEvent.change(screen.getByLabelText(/Mot de passe/), { target: { value: "faux" } });
    fireEvent.submit(container.querySelector("form"));
    expect(await screen.findByText("E-mail ou mot de passe incorrect.")).toBeTruthy();
    expect(localStorage.getItem("demandia_token")).toBeNull();
  });

  test("inscription : crée l'organisation et connecte", async () => {
    const calls = [];
    const { container } = open("#/inscription", { token: false, calls });
    await screen.findByText("Votre nom");
    fireEvent.change(screen.getByLabelText(/Votre nom/), { target: { value: "Alice Martin" } });
    fireEvent.change(screen.getByLabelText(/Nom de votre entreprise/), { target: { value: "Acme" } });
    fireEvent.change(screen.getByLabelText(/Adresse e-mail/), { target: { value: "alice@acme.com" } });
    fireEvent.change(screen.getByLabelText(/Mot de passe/), { target: { value: "motdepasse1" } });
    fireEvent.submit(container.querySelector("form"));
    expect(await screen.findByText(/Votre parcours/)).toBeTruthy();
    expect(JSON.parse(calls.find((c) => c.path === "/auth/register").body)).toMatchObject({ full_name: "Alice Martin", organization_name: "Acme" });
  });

  test("session expirée en cours de route : retour à la connexion", async () => {
    window.location.hash = "#/catalogue";
    localStorage.setItem("demandia_token", "tok");
    const base = makeFetch();
    globalThis.fetch = vi.fn(async (url, opts) => (new URL(url, "http://x").pathname.endsWith("/products")
      ? { ok: false, status: 401, statusText: "x", json: async () => ({ detail: "Session expirée : reconnectez-vous." }) } : base(url, opts)));
    render(<App />);
    expect((await screen.findAllByText("Se connecter")).length).toBeGreaterThan(0);
    expect(localStorage.getItem("demandia_token")).toBeNull();
  });

  test("serveur injoignable : message compréhensible", async () => {
    window.location.hash = "#/accueil";
    localStorage.setItem("demandia_token", "tok");
    globalThis.fetch = vi.fn(async () => { throw new TypeError("fetch failed"); });
    render(<App />);
    expect(await screen.findByText(/Impossible de joindre le serveur DemandIA/)).toBeTruthy();
  });

  test("invitation : on voit l'organisation et on rejoint avec un mot de passe", async () => {
    const calls = [];
    const { container } = open("#/invitation/jeton", { token: false, calls });
    expect(await screen.findByText(/rejoindre « Acme »/)).toBeTruthy();
    fireEvent.change(screen.getByLabelText(/Votre nom/), { target: { value: "Bob Durand" } });
    fireEvent.change(screen.getByLabelText(/Mot de passe/), { target: { value: "motdepasse2" } });
    fireEvent.submit(container.querySelector("form"));
    expect(await screen.findByText(/Votre parcours/)).toBeTruthy();
    expect(JSON.parse(calls.find((c) => c.path === "/auth/accept-invitation").body)).toMatchObject({ token: "jeton", full_name: "Bob Durand" });
  });
});

describe("Rôles", () => {
  const navItems = () => within(document.querySelector("nav")).getAllByRole("button").map((b) => b.textContent);

  test("propriétaire : tout le menu", async () => {
    open("#/accueil");
    await screen.findByText(/Votre parcours/);
    const nav = navItems().join("|");
    for (const t of ["Importer", "Prévisions", "Prévisibilité", "Stock", "Commandes", "Clients", "Équipe et accès", "Mon plan"]) expect(nav).toContain(t);
  });

  test("acheteur : prévisions, stock et commandes, mais ni clients, ni import, ni équipe", async () => {
    open("#/accueil", { role: "acheteur", plan: PRO });
    await screen.findByText(/Votre parcours/);
    const nav = navItems().join("|");
    expect(nav).toContain("Commandes");
    for (const t of ["Clients", "Importer", "Équipe"]) expect(nav).not.toContain(t);
  });

  test("responsable commercial : clients, mais pas les commandes", async () => {
    open("#/accueil", { role: "commercial", plan: PRO });
    await screen.findByText(/Votre parcours/);
    const nav = navItems().join("|");
    expect(nav).toContain("Clients");
    for (const t of ["Commandes", "Stock", "Importer"]) expect(nav).not.toContain(t);
  });

  test("une page interdite n'est pas affichée même en tapant l'adresse", async () => {
    open("#/clients", { role: "acheteur", plan: PRO });
    expect(await screen.findByText(/n'est pas accessible avec votre rôle/)).toBeTruthy();
  });

  test("un membre ne voit pas le bouton « Modifier » du catalogue", async () => {
    open("#/catalogue", { role: "acheteur", plan: PRO });
    await screen.findByText("MUG ROUGE");
    expect(screen.queryByText("Modifier")).toBeNull();
  });
});

describe("DemandIA — écrans métier", () => {
  test("accueil : parcours et invitation au plan Pro (plan Gratuit)", async () => {
    open("#/accueil");
    expect(await screen.findByText("Votre parcours")).toBeTruthy();
    expect(await screen.findByText("Passez au plan Pro")).toBeTruthy();
    expect(screen.getByText(/Bonjour Alice/)).toBeTruthy();
  });

  test("commandes : verrouillées au plan Gratuit avec message clair", async () => {
    open("#/commandes");
    expect(await screen.findByText(/réservé au plan Pro/)).toBeTruthy();
  });

  test("commandes (Pro) : tableau et détail avec formules", async () => {
    open("#/commandes", { plan: PRO });
    fireEvent.click(await screen.findByText("MUG ROUGE"));
    expect(await screen.findByText(/Comment c'est calculé/)).toBeTruthy();
    expect(screen.getByText(/1\.645 × 10\.2 × √2 = 24/)).toBeTruthy();
  });

  test("prévisions : prévisibilité affichée, horizon 12 semaines verrouillé au plan Gratuit", async () => {
    open("#/previsions/A1");
    expect(await screen.findByText(/Ventes prévues par semaine/)).toBeTruthy();
    expect(within(document.querySelector("main")).getByText("Prévisibilité")).toBeTruthy();
    expect(screen.getByText(/Erreur de 18 % sur les 8 dernières semaines/)).toBeTruthy();
    expect(screen.getByText(/12 sem\./).closest("button").disabled).toBe(true);
  });

  test("clients (Pro) : segments et exports Excel", async () => {
    open("#/clients", { plan: PRO });
    expect((await screen.findAllByText("Champions")).length).toBeGreaterThan(1);
    expect(screen.getAllByText(/Exporter en Excel/).length).toBe(2);
  });

  test("catalogue : modification d'un produit envoyée à l'API", async () => {
    const calls = [];
    open("#/catalogue", { calls });
    fireEvent.click((await screen.findAllByText("Modifier"))[0]);
    fireEvent.click(await screen.findByText("Enregistrer"));
    await waitFor(() => expect(calls.some((c) => c.method === "PATCH" && c.path === "/products/A1")).toBe(true));
  });

  test("import : colonnes expliquées et choix remplacer / ajouter", async () => {
    open("#/importer");
    expect(await screen.findByText(/Un fichier de ventes : une ligne par article vendu/)).toBeTruthy();
    expect(screen.getByLabelText(/Remplacer mon historique/).checked).toBe(true);
    expect(screen.getByLabelText(/Ajouter ce fichier à mon historique/)).toBeTruthy();
  });

  test("stock : compteur et enregistrement d'une quantité", async () => {
    const calls = [];
    open("#/stock", { plan: PRO, calls });
    expect(await screen.findByText("1 / 2")).toBeTruthy();
    fireEvent.change(screen.getByLabelText("Stock de A1"), { target: { value: "99" } });
    fireEvent.click(await screen.findByText("Enregistrer"));
    await waitFor(() => expect(calls.find((c) => c.method === "PUT" && c.path === "/stock/A1")).toBeTruthy());
    expect(JSON.parse(calls.find((c) => c.method === "PUT").body)).toMatchObject({ on_hand: 99 });
  });

  test("prévisibilité : verdicts, nature de la demande, clic vers la prévision", async () => {
    open("#/previsibilite");
    expect((await screen.findAllByText("Peu prévisible")).length).toBeGreaterThan(1);
    expect(screen.getByText(/La nature de la demande de chaque produit/)).toBeTruthy();
    fireEvent.click(await screen.findByText("MUG ROUGE"));
    expect(window.location.hash).toBe("#/previsions/A1");
  });

  test("équipe : invitation avec lien à copier, clé d'API affichée une seule fois", async () => {
    const calls = [];
    open("#/equipe", { calls });
    expect(await screen.findByText("Bob Durand")).toBeTruthy();
    fireEvent.change(screen.getByPlaceholderText("collegue@entreprise.com"), { target: { value: "nina@acme.com" } });
    fireEvent.click(screen.getByText("Envoyer l'invitation"));
    expect(await screen.findByText("http://localhost:5173/#/invitation/abc123")).toBeTruthy();
    expect(screen.getByText(/SMTP non configuré/)).toBeTruthy();
    expect(JSON.parse(calls.find((c) => c.path === "/org/invitations" && c.method === "POST").body)).toMatchObject({ email: "nina@acme.com", role: "member" });

    fireEvent.change(screen.getByPlaceholderText(/Connecteur boutique/), { target: { value: "Boutique" } });
    fireEvent.click(screen.getByText("Créer la clé"));
    expect(await screen.findByText("dk_abcd1234_SECRET-KEY-VALUE")).toBeTruthy();
    expect(screen.getByText(/ne sera plus jamais affichée/)).toBeTruthy();
  });

  test("mon plan : seul le propriétaire peut changer de plan", async () => {
    open("#/compte", { role: "owner" });
    expect((await screen.findByText("Choisir Pro")).disabled).toBe(false);
  });
});
