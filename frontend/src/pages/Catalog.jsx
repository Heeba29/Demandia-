import { useState } from "react";
import { patch } from "../api.js";
import { fmt, pct } from "../format.js";
import { go, useApi, useDebounced } from "../hooks.js";
import { useAuth } from "../auth.jsx";
import { Card, Empty, ErrorBox, Loading, Modal, Page, Pagination, useToast } from "../ui.jsx";

const PAGE_SIZE = 25;
const LEVELS = [
  [0.9, "Standard", "≈ 1 rupture sur 10 périodes de livraison"],
  [0.95, "Recommandé", "≈ 1 rupture sur 20"],
  [0.975, "Élevé", "≈ 1 rupture sur 40"],
  [0.99, "Très élevé", "≈ 1 rupture sur 100 (stock de sécurité plus important)"],
];

function EditModal({ product, onClose, onSaved }) {
  const toast = useToast();
  const [lead, setLead] = useState(product.lead_time_weeks);
  const [level, setLevel] = useState(product.service_level);
  const [saving, setSaving] = useState(false);
  const preset = LEVELS.find(([v]) => Math.abs(v - level) < 1e-9);

  async function save() {
    setSaving(true);
    try {
      await patch(`/products/${encodeURIComponent(product.sku)}`, { lead_time_weeks: Number(lead), service_level: Number(level) });
      toast("Enregistré. Ce réglage sera pris en compte au prochain recalcul.");
      onSaved();
    } catch (e) {
      toast(e.detail, "error");
      setSaving(false);
    }
  }

  return (
    <Modal title={`${product.sku} · ${product.description || "Produit"}`} onClose={onClose}>
      <label className="field">
        <span>Délai de livraison du fournisseur</span>
        <div className="stepper">
          <button className="btn" onClick={() => setLead((v) => Math.max(0.5, Number(v) - 0.5))}>−</button>
          <input type="number" min="0.5" max="52" step="0.5" value={lead} onChange={(e) => setLead(e.target.value)} />
          <button className="btn" onClick={() => setLead((v) => Math.min(52, Number(v) + 0.5))}>+</button>
          <span className="muted">semaines</span>
        </div>
        <small className="muted">Temps entre votre commande et la réception en magasin.</small>
      </label>
      <div className="field">
        <span>Niveau de service souhaité</span>
        <div className="presets">
          {LEVELS.map(([v, name]) => (
            <button key={v} className={`preset ${Math.abs(v - level) < 1e-9 ? "active" : ""}`} onClick={() => setLevel(v)}>
              <strong>{pct(v, v === 0.975 ? 1 : 0)}</strong><span>{name}</span>
            </button>
          ))}
        </div>
        <small className="muted">
          {preset ? preset[2] : `Niveau personnalisé : ${pct(Number(level), 1)}`}. Plus il est haut, plus vous gardez de stock de sécurité.
        </small>
      </div>
      <div className="modal-foot">
        <button className="btn" onClick={onClose}>Annuler</button>
        <button className="btn primary" disabled={saving || !(Number(lead) > 0)} onClick={save}>
          {saving ? "Enregistrement…" : "Enregistrer"}
        </button>
      </div>
    </Modal>
  );
}

export default function Catalog() {
  const [search, setSearch] = useState("");
  const [page, setPage] = useState(1);
  const [editing, setEditing] = useState(null);
  const { can } = useAuth();
  const q = useDebounced(search);
  const res = useApi("/products", { search: q, limit: PAGE_SIZE, offset: (page - 1) * PAGE_SIZE });

  return (
    <Page title="Mes produits" subtitle="Réglez le délai de vos fournisseurs et le niveau de service de chaque produit : ils servent au calcul des commandes.">
      <Card>
        <input className="search" placeholder="🔎 Rechercher par code ou description…" value={search}
               onChange={(e) => { setSearch(e.target.value); setPage(1); }} />
        {res.status === "loading" && !res.data && <Loading />}
        {res.status === "error" && <ErrorBox error={res.error} onRetry={res.reload} />}
        {res.data && res.data.total === 0 && (
          <Empty icon="🏷️" title="Aucun produit trouvé" action={!q && <button className="btn primary" onClick={() => go("importer")}>Importer mes ventes</button>}>
            {q ? "Essayez avec un autre mot." : "Votre catalogue se remplit automatiquement à l'import."}
          </Empty>
        )}
        {res.data && res.data.total > 0 && (
          <>
            <table className="table">
              <thead><tr><th>Code</th><th>Description</th><th className="num">Délai</th><th className="num">Niveau de service</th><th /></tr></thead>
              <tbody>
                {res.data.items.map((p) => (
                  <tr key={p.sku}>
                    <td><code>{p.sku}</code></td>
                    <td>{p.description || "—"}</td>
                    <td className="num">{fmt(p.lead_time_weeks, 1)} sem.</td>
                    <td className="num">{pct(p.service_level, 1)}</td>
                    <td className="num">{can("manage_data") && <button className="btn small" onClick={() => setEditing(p)}>Modifier</button>}</td>
                  </tr>
                ))}
              </tbody>
            </table>
            <div className="table-foot">
              <span className="muted">{fmt(res.data.total)} produits</span>
              <Pagination page={page} pages={Math.ceil(res.data.total / PAGE_SIZE)} onChange={setPage} />
            </div>
          </>
        )}
      </Card>
      {editing && <EditModal product={editing} onClose={() => setEditing(null)} onSaved={() => { setEditing(null); res.reload(); }} />}
    </Page>
  );
}
