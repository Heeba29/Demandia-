import { useAuth } from "../auth.jsx";
import { go, useApi } from "../hooks.js";
import { fmt, dateLong } from "../format.js";
import { Card, Chip, Metric, Page, usePlan } from "../ui.jsx";

function Step({ n, title, done, locked, text, actionLabel, to }) {
  return (
    <Card className={`step ${done ? "done" : ""} ${locked ? "locked-step" : ""}`}>
      <div className="step-num">{done ? "✓" : locked ? "🔒" : n}</div>
      <div className="step-body">
        <h3>{title}</h3>
        <p>{text}</p>
      </div>
      <button className={`btn ${done || locked ? "" : "primary"}`} onClick={() => go(to)}>{actionLabel}</button>
    </Card>
  );
}

export default function Home() {
  const plan = usePlan();
  const { can, me } = useAuth();
  const quality = useApi("/quality");
  const analysed = useApi("/products", { analysed_only: true, limit: 1 });
  const orders = useApi(can("read_orders") ? "/orders" : null, { limit: 1 });
  const segments = useApi(can("read_segments") ? "/segments/profile" : null);

  const imported = quality.status === "ok";
  const nProducts = analysed.status === "ok" ? analysed.data.total : 0;
  const counts = orders.status === "ok" ? orders.data.status_counts : {};
  const nClients = segments.status === "ok" ? segments.data.reduce((s, x) => s + x.clients, 0) : 0;
  const first = (me.user?.full_name || "").split(" ")[0];

  const steps = [
    can("manage_data") && { key: "import", title: "Importer vos ventes", done: imported, to: "importer",
      text: imported ? `${fmt(quality.data.data.lignes_conservees)} lignes exploitables, importées le ${dateLong(quality.data.saved_at)}.`
                     : "Envoyez votre historique (CSV ou Excel). Nous contrôlons sa qualité pour vous.",
      actionLabel: imported ? "Voir le rapport" : "Importer" },
    can("manage_data") && { key: "products", title: "Régler vos produits", done: false, to: "catalogue",
      text: "Indiquez le délai de livraison de vos fournisseurs et le niveau de service voulu (recommandé).",
      actionLabel: "Ouvrir mes produits" },
    can("read_forecast") && { key: "forecast", title: "Consulter les prévisions", done: nProducts > 0, to: "previsions",
      text: nProducts ? `${fmt(nProducts)} produits prévus sur ${plan.max_horizon_weeks} semaines, avec fourchette.`
                      : "Les prévisions apparaissent après le premier import.",
      actionLabel: "Voir les prévisions" },
    can("read_orders") && { key: "orders", title: "Passer vos commandes", to: "commandes", locked: orders.status === "locked",
      done: orders.status === "ok" && !counts.Urgent && !counts["Stock inconnu"],
      text: orders.status === "locked" ? "Quantités à commander et stock de sécurité : plan Pro."
            : orders.status === "ok" ? (counts["Stock inconnu"] === orders.data.total
                ? "Renseignez votre stock pour obtenir les quantités à commander."
                : `${fmt(counts.Urgent || 0)} urgents, ${fmt(counts["À commander"] || 0)} à commander.`)
            : "Les propositions apparaissent après le calcul des prévisions.",
      actionLabel: "Voir les commandes" },
    can("read_segments") && { key: "clients", title: "Relancer vos clients", to: "clients", locked: segments.status === "locked",
      done: segments.status === "ok",
      text: segments.status === "locked" ? "Segments clients et listes à exporter : plan Pro."
            : segments.status === "ok" ? `${fmt(nClients)} clients répartis en ${segments.data.length} segments.`
            : "Les segments apparaissent après le calcul.",
      actionLabel: "Voir les clients" },
  ].filter(Boolean);

  return (
    <Page title={`Bonjour${first ? ` ${first}` : ""} 👋`}
          subtitle={`${me.org.name} · ${me.role_label}. DemandIA prévoit vos ventes, vous dit quoi commander et repère les clients à relancer.`}>
      <div className="metrics">
        <Metric label="Votre plan" value={plan.name} hint={`${fmt(plan.max_products)} produits · ${plan.max_horizon_weeks} semaines`} />
        <Metric label="Produits prévus" value={fmt(nProducts)} hint={nProducts ? "avec prévision à jour" : "importez vos ventes"} />
        {can("read_orders") && (
          <Metric label="Produits urgents" value={orders.status === "ok" ? fmt(counts.Urgent || 0) : "—"}
                  tone={counts.Urgent ? "danger" : ""} hint={orders.status === "locked" ? "plan Pro" : "risque de rupture"} />
        )}
        {can("read_segments") && (
          <Metric label="Clients segmentés" value={segments.status === "ok" ? fmt(nClients) : "—"}
                  hint={segments.status === "locked" ? "plan Pro" : "par comportement d'achat"} />
        )}
      </div>

      <h2 className="section-title">Votre parcours</h2>
      <div className="steps">
        {steps.map((s, i) => <Step key={s.key} n={i + 1} {...s} />)}
      </div>
      {plan.name === "Gratuit" && can("manage_plan") && (
        <Card className="promo">
          <div><h3>Passez au plan Pro</h3><p>Commandes automatiques, segmentation et exports, jusqu'à 10 000 produits.</p></div>
          <button className="btn primary" onClick={() => go("compte")}>Comparer les plans <Chip>Pro</Chip></button>
        </Card>
      )}
    </Page>
  );
}
