import { useState } from "react";
import { CartesianGrid, ReferenceLine, ResponsiveContainer, Scatter, ScatterChart, Tooltip, XAxis, YAxis } from "recharts";
import { fmt } from "../format.js";
import { go, useApi, useDebounced } from "../hooks.js";
import { Card, Empty, ErrorBox, Loading, Page, Pagination } from "../ui.jsx";

const PAGE_SIZE = 20;
const COLORS = { "Prévisible": "#16a34a", "Moyennement prévisible": "#f59e0b", "Peu prévisible": "#dc2626", "Historique insuffisant": "#94a3b8" };
const TONES = { "Prévisible": "good", "Moyennement prévisible": "warn", "Peu prévisible": "danger", "Historique insuffisant": "" };
const MEANING = {
  "Prévisible": "L'erreur de prévision est faible : vous pouvez vous fier au chiffre.",
  "Moyennement prévisible": "La prévision donne l'ordre de grandeur ; gardez une marge.",
  "Peu prévisible": "Ventes trop irrégulières : prévoir davantage de stock de sécurité ou commander à la demande.",
  "Historique insuffisant": "Moins de 26 semaines de ventes : trop court pour juger.",
};

export default function Predictability() {
  const [label, setLabel] = useState(null);
  const [search, setSearch] = useState("");
  const [page, setPage] = useState(1);
  const q = useDebounced(search);
  const summary = useApi("/predictability/summary");
  const list = useApi("/predictability", { label, search: q, limit: PAGE_SIZE, offset: (page - 1) * PAGE_SIZE });

  const s = summary.data;
  return (
    <Page title="Prévisibilité" subtitle="Quels produits sont prévisibles, et lesquels ne le sont pas ? Pour chacun, nous cachons les 8 dernières semaines, prévoyons, puis comparons à ce qui s'est vraiment vendu.">
      {summary.status === "loading" && <Loading />}
      {summary.status === "empty" && <Empty icon="🎯" title="Pas encore d'analyse">{summary.error.detail}</Empty>}
      {summary.status === "error" && <ErrorBox error={summary.error} onRetry={summary.reload} />}
      {s && (
        <>
          <div className="metrics">
            {Object.keys(COLORS).map((l) => (
              <button key={l} className={`metric clickable ${TONES[l]} ${label === l ? "selected" : ""}`} onClick={() => { setLabel(label === l ? null : l); setPage(1); }}>
                <div className="metric-label">{l}</div>
                <div className="metric-value">{fmt(s.labels[l] || 0)}</div>
                <div className="metric-hint">{label === l ? "filtre actif" : `${fmt(100 * (s.labels[l] || 0) / s.total)} % des produits`}</div>
              </button>
            ))}
          </div>
          <Card>
            <h3>La nature de la demande de chaque produit</h3>
            <ResponsiveContainer width="100%" height={320}>
              <ScatterChart margin={{ top: 10, right: 20, left: 0, bottom: 20 }}>
                <CartesianGrid strokeDasharray="3 3" />
                <XAxis type="number" dataKey="adi" name="Semaines entre deux ventes" domain={[1, 12]} label={{ value: "Semaines entre deux ventes (ADI)", position: "insideBottom", offset: -10 }} />
                <YAxis type="number" dataKey="cv2" name="Variabilité" domain={[0, "auto"]} label={{ value: "Variabilité des quantités (CV²)", angle: -90, position: "insideLeft" }} />
                <Tooltip cursor={{ strokeDasharray: "3 3" }} formatter={(v) => fmt(v, 2)} />
                <ReferenceLine x={s.thresholds.adi} stroke="#94a3b8" strokeDasharray="4 4" />
                <ReferenceLine y={s.thresholds.cv2} stroke="#94a3b8" strokeDasharray="4 4" />
                {Object.keys(COLORS).map((l) => (
                  <Scatter key={l} name={l} data={s.points.filter((p) => p.label === l)} fill={COLORS[l]} fillOpacity={0.65} isAnimationActive={false} />
                ))}
              </ScatterChart>
            </ResponsiveContainer>
            <div className="legend">
              {Object.keys(COLORS).map((l) => <span key={l}><i className="dot" style={{ background: COLORS[l] }} /> {l}</span>)}
            </div>
            <p className="muted small">
              En bas à gauche : demande <strong>lisse</strong> (vend chaque semaine, quantités régulières). En haut à gauche : <strong>erratique</strong>.
              En bas à droite : <strong>intermittente</strong> (souvent zéro). En haut à droite : <strong>par à-coups</strong>, le plus difficile.
              Répartition : {Object.entries(s.categories).map(([k, v]) => `${k} ${fmt(v)}`).join(" · ")}.
            </p>
          </Card>
          <Card>
            <input className="search" placeholder="🔎 Rechercher un produit…" value={search} onChange={(e) => { setSearch(e.target.value); setPage(1); }} />
            {label && <p className="muted small">{MEANING[label]}</p>}
            {list.data && (
              <>
                <table className="table clickable-rows">
                  <thead><tr><th>Produit</th><th>Verdict</th><th>Nature de la demande</th><th className="num">Erreur (WAPE)</th><th className="num">MASE</th></tr></thead>
                  <tbody>
                    {list.data.items.map((p) => (
                      <tr key={p.sku} onClick={() => go("previsions", p.sku)} tabIndex={0} onKeyDown={(e) => e.key === "Enter" && go("previsions", p.sku)}>
                        <td><strong>{p.description || p.sku}</strong><div className="muted small">{p.sku}</div></td>
                        <td><span className={`chip ${TONES[p.label] || "muted"}`}>{p.label}</span></td>
                        <td>{({ smooth: "Lisse", erratic: "Erratique", intermittent: "Intermittente", lumpy: "Par à-coups" })[p.category]}</td>
                        <td className="num">{p.wape == null ? "—" : `${fmt(p.wape * 100)} %`}</td>
                        <td className="num">{p.mase == null ? "—" : fmt(p.mase, 2)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
                <div className="table-foot">
                  <span className="muted">{fmt(list.data.total)} produits · cliquez une ligne pour voir sa prévision</span>
                  <Pagination page={page} pages={Math.ceil(list.data.total / PAGE_SIZE)} onChange={setPage} />
                </div>
                <p className="muted small">WAPE : erreur absolue totale divisée par les ventes réelles (0 % = parfait). MASE : inférieur à 1 = mieux qu'une prévision naïve « comme la semaine dernière ».</p>
              </>
            )}
          </Card>
        </>
      )}
    </Page>
  );
}
