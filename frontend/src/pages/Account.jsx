import { useContext, useState } from "react";
import { post, put } from "../api.js";
import { useAuth } from "../auth.jsx";
import { useApi } from "../hooks.js";
import { Card, Chip, ErrorBox, Loading, Page, PlanContext, usePlan, useToast } from "../ui.jsx";

const OFFERS = [
  { id: "gratuit", name: "Gratuit", price: "0 €", lines: ["100 produits", "Prévision à 4 semaines", "Rapport de qualité des données", "Prévisibilité de chaque produit", "Catalogue et niveaux de service"], locked: ["Propositions de commande", "Segmentation clients", "Exports Excel et CSV"] },
  { id: "pro", name: "Pro", price: "Sur devis", lines: ["10 000 produits", "Prévision à 12 semaines", "Propositions de commande", "Segmentation clients", "Exports Excel et CSV"], locked: [] },
];

export default function Account() {
  const plan = usePlan();
  const { can, me } = useAuth();
  const { reloadPlan } = useContext(PlanContext);
  const toast = useToast();
  const jobs = useApi(can("read_jobs") ? "/jobs" : null, { limit: 8 });
  const [busy, setBusy] = useState(false);

  async function choose(id) {
    setBusy(true);
    try {
      await put("/org/plan", { plan: id });
      await post("/recompute");
      await reloadPlan();
      toast("Plan modifié. Le recalcul est lancé : cela peut prendre une ou deux minutes.");
      setTimeout(jobs.reload, 3000);
    } catch (e) {
      toast(e.detail, "error");
    } finally {
      setBusy(false);
    }
  }

  async function recompute() {
    try {
      await post("/recompute");
      toast("Recalcul lancé en arrière-plan.");
      setTimeout(jobs.reload, 3000);
    } catch (e) {
      toast(e.detail, "error");
    }
  }

  return (
    <Page title="Mon plan" subtitle={`Organisation « ${me.org.name} » : comparez les offres et suivez les calculs automatiques.`}>
      <div className="plans">
        {OFFERS.map((o) => {
          const current = o.name === plan.name;
          return (
            <Card key={o.id} className={`plan ${current ? "current" : ""}`}>
              <div className="plan-head"><h2>{o.name}</h2>{current && <Chip>En cours</Chip>}</div>
              <div className="price">{o.price}</div>
              <ul>
                {o.lines.map((l) => <li key={l}>✅ {l}</li>)}
                {o.locked.map((l) => <li key={l} className="muted">❌ {l}</li>)}
              </ul>
              <button className={`btn ${current ? "" : "primary"}`} disabled={current || busy || !can("manage_plan")} onClick={() => choose(o.id)}>
                {current ? "Plan actuel" : `Choisir ${o.name}`}
              </button>
            </Card>
          );
        })}
      </div>
      <p className="muted small">
        {can("manage_plan") ? "Démonstration : le changement de plan est immédiat et sans paiement." : "Seul le propriétaire de l'organisation peut changer de plan."}
      </p>

      {can("manage_data") && (
        <>
          <h2 className="section-title">Calculs automatiques</h2>
          <Card>
            <p>Vos prévisions, commandes et segments sont recalculés <strong>chaque nuit à 2 h</strong> par le worker.</p>
            <button className="btn" onClick={recompute}>Recalculer maintenant</button>
            {can("read_jobs") && (
              <>
                <h3>Dernières tâches</h3>
                {jobs.status === "loading" && !jobs.data && <Loading />}
                {jobs.status === "error" && <ErrorBox error={jobs.error} onRetry={jobs.reload} />}
                {jobs.data && (jobs.data.length === 0 ? <p className="muted">Aucune tâche pour l'instant.</p> : (
                  <table className="table">
                    <thead><tr><th>Tâche</th><th>Demandée le</th><th>Statut</th></tr></thead>
                    <tbody>
                      {jobs.data.map((j) => (
                        <tr key={j.id}>
                          <td>{j.name === "import_ventes" ? "Import des ventes" : j.name === "recalcul_nocturne" ? "Recalcul" : j.name}</td>
                          <td>{new Date(j.created_at).toLocaleString("fr-FR")}</td>
                          <td><Chip>{j.status}</Chip></td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                ))}
                <button className="btn small" onClick={jobs.reload}>Actualiser</button>
              </>
            )}
          </Card>
        </>
      )}
    </Page>
  );
}
