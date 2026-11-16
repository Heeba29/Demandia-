import { useState } from "react";
import { download } from "../api.js";
import { fmt, slug } from "../format.js";
import { go, useApi } from "../hooks.js";
import { Card, Empty, ErrorBox, Loading, Locked, Page, useToast } from "../ui.jsx";

const COLORS = { Champions: "#16a34a", Fidèles: "#2563eb", "À relancer": "#f59e0b", Inactifs: "#6b7280" };
const MEANING = {
  Champions: "Achètent souvent, récemment, et dépensent le plus.",
  Fidèles: "Clients récents, au panier plus modeste.",
  "À relancer": "Bons clients qui ne sont pas revenus depuis un moment.",
  Inactifs: "Absents depuis longtemps, achats rares et petits.",
};

function SegmentList({ segment }) {
  const res = useApi("/segments", { segment, limit: 100 });
  if (res.status === "loading") return <Loading />;
  if (res.status === "error") return <ErrorBox error={res.error} onRetry={res.reload} />;
  return (
    <div className="segment-list">
      <table className="table">
        <thead><tr><th>Client</th><th className="num">Dernier achat</th><th className="num">Factures</th><th className="num">Montant</th><th className="num">Note RFM</th></tr></thead>
        <tbody>
          {res.data.items.map((c) => (
            <tr key={c.customer_id}>
              <td>#{c.customer_id}</td>
              <td className="num">il y a {fmt(c.recency)} j</td>
              <td className="num">{fmt(c.frequency)}</td>
              <td className="num">{fmt(c.monetary)}</td>
              <td className="num"><code>{c.rfm_score}</code></td>
            </tr>
          ))}
        </tbody>
      </table>
      <div className="muted small">{res.data.total > 100 ? `100 premiers clients sur ${fmt(res.data.total)} (triés par montant). L'export contient la liste complète.` : `${fmt(res.data.total)} clients`}</div>
    </div>
  );
}

export default function Segments() {
  const toast = useToast();
  const res = useApi("/segments/profile");
  const [open, setOpen] = useState(null);
  const exportFile = (segment, format) =>
    download("/export/segments", { segment, format }, `segment_${slug(segment)}.${format}`).catch((e) => toast(e.detail, "error"));

  return (
    <Page title="Clients" subtitle="Vos clients regroupés selon leur comportement d'achat, pour cibler vos relances.">
      {res.status === "loading" && !res.data && <Loading />}
      {res.status === "locked" && <Locked feature="La segmentation clients" detail={res.error.detail} />}
      {res.status === "empty" && <Empty icon="👥" title="Pas encore de segments" action={<button className="btn primary" onClick={() => go("importer")}>Importer mes ventes</button>}>{res.error.detail}</Empty>}
      {res.status === "error" && <ErrorBox error={res.error} onRetry={res.reload} />}
      {res.status === "ok" && (
        <>
          <Card>
            <h3>Qui rapporte quoi ?</h3>
            <div className="stack" aria-label="Part du chiffre d'affaires par segment">
              {res.data.map((s) => (
                <div key={s.segment} className="stack-part" style={{ width: `${s.part_du_ca_pct}%`, background: COLORS[s.segment] }}
                     title={`${s.segment} : ${s.part_du_ca_pct} % du chiffre d'affaires`}>
                  {s.part_du_ca_pct >= 8 && `${fmt(s.part_du_ca_pct)} %`}
                </div>
              ))}
            </div>
            <div className="legend">
              {res.data.map((s) => <span key={s.segment}><i className="dot" style={{ background: COLORS[s.segment] }} /> {s.segment}</span>)}
              <span className="muted">· part du chiffre d'affaires</span>
            </div>
          </Card>
          <div className="segment-grid">
            {res.data.map((s) => (
              <Card key={s.segment} className="segment-card">
                <div className="segment-top" style={{ borderColor: COLORS[s.segment] }}>
                  <h3>{s.segment}</h3>
                  <span className="muted">{MEANING[s.segment]}</span>
                </div>
                <div className="segment-stats">
                  <div><strong>{fmt(s.clients)}</strong><span>clients</span></div>
                  <div><strong>{fmt(s.part_du_ca_pct, 1)} %</strong><span>du CA</span></div>
                  <div><strong>{fmt(s.recence_moy_jours)} j</strong><span>depuis le dernier achat</span></div>
                  <div><strong>{fmt(s.frequence_moy, 1)}</strong><span>factures en moyenne</span></div>
                  <div><strong>{fmt(s.montant_moy)}</strong><span>panier cumulé moyen</span></div>
                </div>
                <div className="action">💡 {s.action}</div>
                <div className="segment-btns">
                  <button className="btn" onClick={() => setOpen(open === s.segment ? null : s.segment)}>
                    {open === s.segment ? "Masquer la liste" : "Voir la liste"}
                  </button>
                  <button className="btn primary" onClick={() => exportFile(s.segment, "xlsx")}>⬇ Exporter en Excel</button>
                  <button className="btn" onClick={() => exportFile(s.segment, "csv")} title="Fichier CSV (séparateur point-virgule)">CSV</button>
                </div>
                {open === s.segment && <SegmentList segment={s.segment} />}
              </Card>
            ))}
          </div>
        </>
      )}
    </Page>
  );
}
