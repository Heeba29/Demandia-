import { useMemo, useState } from "react";
import { download } from "../api.js";
import { fmt, pct } from "../format.js";
import { go, useApi, useDebounced } from "../hooks.js";
import { Card, Chip, Drawer, Empty, ErrorBox, Loading, Locked, Metric, Notice, Page, Pagination, useToast } from "../ui.jsx";

const PAGE_SIZE = 25;
const STATUSES = ["Urgent", "À commander", "Stock inconnu", "OK"];
const TONES = { Urgent: "danger", "À commander": "warn", OK: "good", "Stock inconnu": "" };
const WHY = {
  Urgent: "Votre stock ne couvre pas la demande attendue pendant la livraison : une rupture est probable avant l'arrivée de la marchandise.",
  "À commander": "Votre stock est passé sous le point de commande : il est temps de commander.",
  OK: "Votre stock est suffisant pour l'instant.",
  "Stock inconnu": "Aucun stock n'est renseigné pour ce produit : impossible de calculer la quantité.",
};

function Detail({ o, onClose }) {
  const needs = o.status === "Urgent" || o.status === "À commander";
  return (
    <Drawer title={o.description || o.sku} onClose={onClose}>
      <p><Chip>{o.status}</Chip> <code>{o.sku}</code></p>
      <p>{WHY[o.status]}</p>
      {needs && (
        <Card className="qty">
          <div className="muted">Quantité conseillée</div>
          <div className="qty-num">{fmt(o.order_qty)}</div>
          <div className="muted small">
            ≈ point de commande ({fmt(o.reorder_point)}) + 4 semaines de demande ({fmt(o.mean_demand * 4)}) − stock disponible ({fmt(o.position)})
          </div>
        </Card>
      )}
      <h3>Comment c'est calculé ?</h3>
      <div className="formula">
        <div className="formula-title">1. Stock de sécurité</div>
        <div className="muted small">Réserve qui vous protège des ventes plus fortes que prévu.</div>
        <code>z × σ × √L = {o.formula_safety_stock}</code>
      </div>
      <div className="formula">
        <div className="formula-title">2. Point de commande</div>
        <div className="muted small">Quand votre stock passe sous ce seuil, commandez.</div>
        <code>d̄ × L + stock de sécurité = {o.formula_reorder_point}</code>
      </div>
      <dl className="legend-list">
        <dt>L</dt><dd>délai du fournisseur : {fmt(o.lead_time_weeks, 1)} semaines</dd>
        <dt>z</dt><dd>coefficient du niveau de service ({pct(o.service_level, 1)}) : {fmt(o.z, 3)}</dd>
        <dt>σ</dt><dd>erreur typique de la prévision, par semaine : {fmt(o.sigma, 1)}</dd>
        <dt>d̄</dt><dd>ventes prévues par semaine : {fmt(o.mean_demand, 1)}</dd>
        <dt>Stock</dt><dd>{o.on_hand === null ? "non renseigné" : `${fmt(o.on_hand)} en rayon + ${fmt(o.on_order || 0)} déjà commandés`}</dd>
      </dl>
      {o.lead_exceeds_horizon && <Notice kind="warn">Le délai fournisseur dépasse l'horizon de prévision : la demande est estimée à partir des semaines disponibles.</Notice>}
      <button className="btn" onClick={() => { onClose(); go("previsions", o.sku); }}>Voir la prévision de ce produit →</button>
    </Drawer>
  );
}

export default function Orders() {
  const toast = useToast();
  const res = useApi("/orders", { limit: 1000 });
  const [status, setStatus] = useState(null);
  const [search, setSearch] = useState("");
  const [page, setPage] = useState(1);
  const [open, setOpen] = useState(null);
  const q = useDebounced(search).toLowerCase();

  const rows = useMemo(() => (res.data?.items || []).filter((o) =>
    (!status || o.status === status) &&
    (!q || o.sku.toLowerCase().includes(q) || (o.description || "").toLowerCase().includes(q))), [res.data, status, q]);

  const exportFile = (format) =>
    download("/export/orders", { format }, `propositions_commande.${format}`).catch((e) => toast(e.detail, "error"));

  return (
    <Page title="Commandes" subtitle="Quoi commander, en quelle quantité et quand."
          actions={res.status === "ok" && (
            <>
              <button className="btn primary" onClick={() => exportFile("xlsx")}>⬇ Exporter en Excel</button>
              <button className="btn" onClick={() => exportFile("csv")} title="Fichier CSV (séparateur point-virgule)">CSV</button>
            </>
          )}>
      {res.status === "loading" && !res.data && <Loading />}
      {res.status === "locked" && <Locked feature="Les propositions de commande" detail={res.error.detail} />}
      {res.status === "empty" && <Empty icon="🛒" title="Pas encore de proposition" action={<button className="btn primary" onClick={() => go("importer")}>Importer mes ventes</button>}>{res.error.detail}</Empty>}
      {res.status === "error" && <ErrorBox error={res.error} onRetry={res.reload} />}
      {res.status === "ok" && (
        <>
          <div className="metrics">
            {STATUSES.map((s) => (
              <button key={s} className={`metric clickable ${TONES[s]} ${status === s ? "selected" : ""}`}
                      onClick={() => { setStatus(status === s ? null : s); setPage(1); }}>
                <div className="metric-label">{s}</div>
                <div className="metric-value">{fmt(res.data.status_counts[s] || 0)}</div>
                <div className="metric-hint">{status === s ? "filtre actif" : "cliquer pour filtrer"}</div>
              </button>
            ))}
          </div>
          {res.data.status_counts["Stock inconnu"] === res.data.total && (
            <Notice kind="warn">Aucun stock n'est renseigné : les quantités à commander ne peuvent pas être calculées.</Notice>
          )}
          <Card>
            <input className="search" placeholder="🔎 Rechercher un produit…" value={search}
                   onChange={(e) => { setSearch(e.target.value); setPage(1); }} />
            {rows.length === 0 ? <Empty icon="🔎" title="Aucun résultat">Modifiez le filtre ou la recherche.</Empty> : (
              <>
                <table className="table clickable-rows">
                  <thead><tr><th>Produit</th><th>Statut</th><th className="num">Stock</th><th className="num">Point de commande</th><th className="num">À commander</th></tr></thead>
                  <tbody>
                    {rows.slice((page - 1) * PAGE_SIZE, page * PAGE_SIZE).map((o) => (
                      <tr key={o.sku} onClick={() => setOpen(o)} tabIndex={0} onKeyDown={(e) => e.key === "Enter" && setOpen(o)}>
                        <td><strong>{o.description || o.sku}</strong><div className="muted small">{o.sku}</div></td>
                        <td><Chip>{o.status}</Chip></td>
                        <td className="num">{o.position === null ? "—" : fmt(o.position)}</td>
                        <td className="num">{fmt(o.reorder_point)}</td>
                        <td className="num qty-cell">{o.order_qty > 0 ? fmt(o.order_qty) : "—"}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
                <div className="table-foot">
                  <span className="muted">{fmt(rows.length)} produits · cliquez une ligne pour voir le calcul</span>
                  <Pagination page={page} pages={Math.ceil(rows.length / PAGE_SIZE)} onChange={setPage} />
                </div>
              </>
            )}
          </Card>
        </>
      )}
      {open && <Detail o={open} onClose={() => setOpen(null)} />}
    </Page>
  );
}
