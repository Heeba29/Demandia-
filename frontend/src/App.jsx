import { useMemo } from "react";
import { AuthProvider, useAuth } from "./auth.jsx";
import { go, useRoute } from "./hooks.js";
import { ErrorBox, Loading, Notice, PlanContext, ToastProvider } from "./ui.jsx";
import Home from "./pages/Home.jsx";
import Import from "./pages/Import.jsx";
import Catalog from "./pages/Catalog.jsx";
import Forecast from "./pages/Forecast.jsx";
import Predictability from "./pages/Predictability.jsx";
import Stock from "./pages/Stock.jsx";
import Orders from "./pages/Orders.jsx";
import Segments from "./pages/Segments.jsx";
import Team from "./pages/Team.jsx";
import Account from "./pages/Account.jsx";
import Login from "./pages/Login.jsx";
import AcceptInvite from "./pages/AcceptInvite.jsx";

// Chaque entrée : page, droit nécessaire (voir permissions.py), numéro d'étape du parcours
const PAGES = [
  { id: "accueil", label: "Accueil", icon: "🏠", view: () => <Home /> },
  { id: "importer", label: "Importer mes ventes", icon: "📥", perm: "manage_data", step: 1, view: () => <Import /> },
  { id: "catalogue", label: "Mes produits", icon: "🏷️", perm: "read_catalog", step: 2, view: () => <Catalog /> },
  { id: "previsions", label: "Prévisions", icon: "📈", perm: "read_forecast", step: 3, view: (arg) => <Forecast sku={arg} /> },
  { id: "previsibilite", label: "Prévisibilité", icon: "🎯", perm: "read_predictability", view: () => <Predictability /> },
  { id: "stock", label: "Stock", icon: "🗃️", perm: "read_orders", view: () => <Stock /> },
  { id: "commandes", label: "Commandes", icon: "🛒", perm: "read_orders", step: 4, view: () => <Orders /> },
  { id: "clients", label: "Clients", icon: "👥", perm: "read_segments", step: 5, view: () => <Segments /> },
  { id: "equipe", label: "Équipe et accès", icon: "🤝", perm: "manage_team", view: () => <Team /> },
  { id: "compte", label: "Mon plan", icon: "⚙️", view: () => <Account /> },
];

function Shell() {
  const { status, me, error, can, logout, switchOrg, reload } = useAuth();
  const { page, arg } = useRoute();
  const planValue = useMemo(() => ({ plan: me?.org?.plan ?? null, reloadPlan: reload }), [me, reload]);

  if (page === "invitation") return <AcceptInvite token={arg} />;
  if (status === "loading") return <div className="auth-screen"><Loading /></div>;
  if (status === "error") return <div className="auth-screen"><ErrorBox error={error} onRetry={reload} /></div>;
  if (status === "anonymous") return <Login key={page} mode={page === "inscription" ? "inscription" : "connexion"} />;

  const visible = PAGES.filter((p) => !p.perm || can(p.perm));
  const current = PAGES.find((p) => p.id === page) ?? PAGES[0];
  const allowed = !current.perm || can(current.perm);

  return (
    <PlanContext.Provider value={planValue}>
      <div className="layout">
        <aside className="sidebar">
          <div className="brand">📦 DemandIA</div>
          <nav>
            {visible.map((n) => (
              <button key={n.id} className={`nav-item ${current.id === n.id ? "active" : ""}`} onClick={() => go(n.id)}
                      aria-current={current.id === n.id ? "page" : undefined}>
                <span className="nav-icon">{n.icon}</span>
                <span>{n.label}</span>
                {n.step && <span className="nav-step">{n.step}</span>}
              </button>
            ))}
          </nav>
          <div className="sidebar-foot">
            <div className="user-box">
              <strong>{me.user?.full_name ?? "Clé d'API"}</strong>
              <span>{me.role_label}</span>
              {me.memberships.length > 1 ? (
                <select value={me.org.id} onChange={(e) => switchOrg(e.target.value)} aria-label="Organisation">
                  {me.memberships.map((m) => <option key={m.org_id} value={m.org_id}>{m.org_name}</option>)}
                </select>
              ) : <span>{me.org.name}</span>}
              <button className="link-btn" onClick={logout}>Se déconnecter</button>
            </div>
            <button className="plan-badge" onClick={() => go("compte")}>
              Plan <strong>{me.org.plan.name}</strong>
              {me.org.plan.name === "Gratuit" && <span className="upgrade">Passer au Pro →</span>}
            </button>
          </div>
        </aside>
        <main className="content">
          {allowed ? current.view(arg) : (
            <Notice kind="warn">🔐 Cette page n'est pas accessible avec votre rôle ({me.role_label}).</Notice>
          )}
        </main>
      </div>
    </PlanContext.Provider>
  );
}

export default function App() {
  return (
    <ToastProvider>
      <AuthProvider>
        <Shell />
      </AuthProvider>
    </ToastProvider>
  );
}
