import { useState } from "react";
import { Area, CartesianGrid, ComposedChart, Line, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { dateShort, fmt } from "../format.js";
import { go, useApi, useDebounced } from "../hooks.js";
import { Card, Empty, ErrorBox, Loading, Metric, Notice, Page, usePlan } from "../ui.jsx";

const MODELS = {
  "moyenne mobile": "Moyenne des 8 dernières semaines",
  "lissage exponentiel": "Moyenne qui donne plus de poids aux semaines récentes",
  "croston-sba": "Méthode pour produits à ventes irrégulières",
  "moyenne simple": "Historique court : simple moyenne",
};

function ChartTooltip({ active, payload, label }) {
  if (!active || !payload?.length) return null;
  const row = payload[0].payload;
  return (
    <div className="tooltip">
      <strong>Semaine du {new Date(label).toLocaleDateString("fr-FR", { day: "numeric", month: "long" })}</strong>
      {row.quantity !== undefined && <div>Ventes : {fmt(row.quantity)}</div>}
      {row.forecast !== undefined && (
        <>
          <div>Prévision : {fmt(row.forecast, 1)}</div>
          <div className="muted">Fourchette : {fmt(row.band[0], 1)} à {fmt(row.band[1], 1)}</div>
        </>
      )}
    </div>
  );
}

function ProductPicker({ selected }) {
  const [search, setSearch] = useState("");
  const q = useDebounced(search);
  const list = useApi("/products", { analysed_only: true, search: q, limit: 40 });
  return (
    <Card className="picker">
      <input className="search" placeholder="🔎 Chercher un produit…" value={search} onChange={(e) => setSearch(e.target.value)} />
      {list.status === "loading" && !list.data && <Loading />}
      <ul className="picker-list">
        {list.data?.items.map((p) => (
          <li key={p.sku}>
            <button className={`picker-item ${p.sku === selected ? "active" : ""}`} onClick={() => go("previsions", p.sku)}>
              <strong>{p.description || p.sku}</strong><span className="muted">{p.sku}</span>
            </button>
          </li>
        ))}
      </ul>
      {list.data && <div className="muted small">{fmt(list.data.total)} produits prévus</div>}
    </Card>
  );
}

function ForecastView({ sku }) {
  const plan = usePlan();
  const [weeks, setWeeks] = useState(Math.min(8, plan.max_horizon_weeks));
  const res = useApi(`/forecast/${encodeURIComponent(sku)}`, { weeks });

  if (res.status === "loading" && !res.data) return <Loading />;
  if (res.status === "locked") return <Notice kind="warn">🔒 {res.error.detail}</Notice>;
  if (res.status === "empty") return <Empty icon="📈" title="Pas de prévision">{res.error.detail}</Empty>;
  if (res.status === "error") return <ErrorBox error={res.error} onRetry={res.reload} />;
  const d = res.data;
  if (!d) return null;

  const rows = [
    ...d.history.map((h) => ({ week: h.week, quantity: h.quantity })),
    ...d.forecast.map((f) => ({ week: f.week, forecast: f.forecast, band: [f.lower, f.upper] })),
  ];
  const lastHistory = d.history.at(-1)?.week;
  const total = d.forecast.reduce((s, f) => s + f.forecast, 0);
  const first = d.forecast[0];

  return (
    <>
      <div className="forecast-head">
        <h2>{d.description || sku} <small className="muted">{sku}</small></h2>
        <div className="seg-toggle" role="group" aria-label="Horizon de prévision">
          {[4, 8, 12].map((w) => {
            const locked = w > plan.max_horizon_weeks;
            return (
              <button key={w} className={`toggle ${weeks === w ? "active" : ""}`} disabled={locked}
                      title={locked ? "Disponible avec le plan Pro" : undefined} onClick={() => setWeeks(w)}>
                {w} sem. {locked && "🔒"}
              </button>
            );
          })}
        </div>
      </div>
      <div className="metrics">
        <Metric label="Ventes prévues par semaine" value={fmt(first.forecast, 1)} />
        <Metric label={`Total sur ${d.horizon_weeks} semaines`} value={fmt(total)} />
        <Metric label="Fourchette (80 %)" value={`${fmt(first.lower)} – ${fmt(first.upper)}`} hint="par semaine" />
        <Metric label="Méthode" value={d.model} hint={MODELS[d.model]} />
        <Metric label="Prévisibilité" value={d.predictability?.label ?? "—"}
                tone={d.predictability?.label === "Prévisible" ? "good" : d.predictability?.label === "Peu prévisible" ? "danger" : ""}
                hint={d.predictability?.wape != null ? `Erreur de ${fmt(d.predictability.wape * 100)} % sur les 8 dernières semaines` : "Historique trop court"} />
      </div>
      <Card>
        <ResponsiveContainer width="100%" height={340}>
          <ComposedChart data={rows} margin={{ top: 10, right: 16, left: 0, bottom: 0 }}>
            <CartesianGrid strokeDasharray="3 3" vertical={false} />
            <XAxis dataKey="week" tickFormatter={dateShort} minTickGap={28} />
            <YAxis tickFormatter={(v) => fmt(v)} width={60} />
            <Tooltip content={<ChartTooltip />} />
            <Area dataKey="band" stroke="none" fill="#f97316" fillOpacity={0.2} isAnimationActive={false} connectNulls />
            <Line dataKey="quantity" stroke="#2563eb" strokeWidth={2} dot={false} isAnimationActive={false} connectNulls />
            <Line dataKey="forecast" stroke="#f97316" strokeWidth={2} strokeDasharray="6 4" dot={{ r: 3 }} isAnimationActive={false} connectNulls />
            {lastHistory && <ReferenceLine x={lastHistory} stroke="#94a3b8" strokeDasharray="2 2" />}
          </ComposedChart>
        </ResponsiveContainer>
        <div className="legend">
          <span><i className="dot blue" /> Ventes passées</span>
          <span><i className="dot orange" /> Prévision</span>
          <span><i className="dot band" /> Fourchette à 80 % : 8 fois sur 10, les ventes réelles devraient s'y trouver</span>
        </div>
      </Card>
      {weeks < d.horizon_weeks || plan.name === "Gratuit" ? (
        <Notice>Votre plan {plan.name} permet des prévisions jusqu'à {plan.max_horizon_weeks} semaines.</Notice>
      ) : null}
    </>
  );
}

export default function Forecast({ sku }) {
  const first = useApi(sku ? null : "/products", { analysed_only: true, limit: 1 });
  const current = sku || first.data?.items?.[0]?.sku;
  return (
    <Page title="Prévisions" subtitle="Combien de chaque produit allez-vous vendre dans les prochaines semaines ?">
      {first.status === "ok" && !first.data.items.length && (
        <Empty icon="📈" title="Aucune prévision pour l'instant" action={<button className="btn primary" onClick={() => go("importer")}>Importer mes ventes</button>}>
          Les prévisions apparaissent dès que vos ventes sont importées.
        </Empty>
      )}
      {current && (
        <div className="split">
          <ProductPicker selected={current} />
          <div className="split-main"><ForecastView key={current} sku={current} /></div>
        </div>
      )}
    </Page>
  );
}
