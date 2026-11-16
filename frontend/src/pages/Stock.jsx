import { useRef, useState } from "react";
import { put, upload } from "../api.js";
import { useAuth } from "../auth.jsx";
import { fmt } from "../format.js";
import { go, useApi, useDebounced } from "../hooks.js";
import { Card, Empty, ErrorBox, Loading, Metric, Notice, Page, Pagination, useToast } from "../ui.jsx";

const PAGE_SIZE = 25;

function downloadTemplate() {
  const csv = "\ufeffCode produit;Stock en rayon;Déjà commandé\n85123A;120;0\n22197;40;200\n";
  const link = document.createElement("a");
  link.href = URL.createObjectURL(new Blob([csv], { type: "text/csv;charset=utf-8" }));
  link.download = "modele_stock.csv";
  link.click();
  URL.revokeObjectURL(link.href);
}

function Row({ item, editable, onSaved }) {
  const toast = useToast();
  const [vals, setVals] = useState({ on_hand: item.on_hand ?? "", on_order: item.on_order ?? 0 });
  const dirty = String(vals.on_hand) !== String(item.on_hand ?? "") || Number(vals.on_order) !== Number(item.on_order ?? 0);
  async function save() {
    try {
      await put(`/stock/${encodeURIComponent(item.sku)}`, { on_hand: Number(vals.on_hand), on_order: Number(vals.on_order) });
      toast("Stock enregistré. Les commandes sont recalculées.");
      onSaved();
    } catch (e) {
      toast(e.detail, "error");
    }
  }
  return (
    <tr>
      <td><strong>{item.description || item.sku}</strong><div className="muted small">{item.sku}</div></td>
      <td className="num">{editable ? <input className="num-input" type="number" min="0" value={vals.on_hand} aria-label={`Stock de ${item.sku}`}
                                              onChange={(e) => setVals({ ...vals, on_hand: e.target.value })} /> : fmt(item.on_hand)}</td>
      <td className="num">{editable ? <input className="num-input" type="number" min="0" value={vals.on_order} aria-label={`Commandé pour ${item.sku}`}
                                              onChange={(e) => setVals({ ...vals, on_order: e.target.value })} /> : fmt(item.on_order)}</td>
      <td className="num">{editable && dirty && vals.on_hand !== "" && <button className="btn small primary" onClick={save}>Enregistrer</button>}</td>
    </tr>
  );
}

export default function Stock() {
  const { can } = useAuth();
  const toast = useToast();
  const input = useRef(null);
  const [search, setSearch] = useState("");
  const [onlyMissing, setOnlyMissing] = useState(false);
  const [page, setPage] = useState(1);
  const [mode, setMode] = useState("update");
  const [report, setReport] = useState(null);
  const [busy, setBusy] = useState(false);
  const q = useDebounced(search);
  const res = useApi("/stock", { search: q, only_missing: onlyMissing, limit: PAGE_SIZE, offset: (page - 1) * PAGE_SIZE });
  const editable = can("manage_data");

  async function send(file) {
    if (!file) return;
    setBusy(true);
    try {
      setReport(await upload("/stock/import", file, { mode }));
      res.reload();
    } catch (e) {
      toast(e.detail, "error");
    } finally {
      setBusy(false);
      input.current.value = "";
    }
  }

  const d = res.data;
  return (
    <Page title="Stock" subtitle="Le stock en rayon de chaque produit : sans lui, DemandIA ne peut pas calculer les quantités à commander.">
      {d && (
        <div className="metrics">
          <Metric label="Produits avec un stock renseigné" value={`${fmt(d.renseignes)} / ${fmt(d.produits)}`}
                  tone={d.renseignes === d.produits ? "good" : d.renseignes === 0 ? "danger" : "warn"} />
        </div>
      )}
      {editable && (
        <Card>
          <h3>Importer votre stock</h3>
          <p className="muted small">Un fichier CSV ou Excel avec une ligne par produit : <strong>Code produit</strong>, <strong>Stock</strong> et, facultatif, <strong>Déjà commandé</strong>.</p>
          <div className="inline-form">
            <select value={mode} onChange={(e) => setMode(e.target.value)} aria-label="Mode d'import du stock">
              <option value="update">Mettre à jour les produits du fichier</option>
              <option value="replace">Remplacer tout le stock</option>
            </select>
            <button className="btn primary" disabled={busy} onClick={() => input.current.click()}>{busy ? "Envoi…" : "Choisir un fichier"}</button>
            <button className="btn" onClick={downloadTemplate}>⬇ Modèle de fichier</button>
            <input ref={input} type="file" accept=".csv,.xlsx,.xls" hidden onChange={(e) => send(e.target.files[0])} />
          </div>
          {report && (
            <Notice kind={report.codes_inconnus ? "warn" : "info"}>
              {fmt(report.produits_mis_a_jour)} produits mis à jour
              {report.codes_inconnus > 0 && <> · {fmt(report.codes_inconnus)} codes inconnus ignorés (ex. {report.exemples_inconnus.join(", ")})</>}
              {report.commandes_recalculees != null && <> · commandes recalculées pour {fmt(report.commandes_recalculees)} produits</>}.
            </Notice>
          )}
        </Card>
      )}
      <Card>
        <div className="inline-form">
          <input className="search" placeholder="🔎 Rechercher un produit…" value={search} onChange={(e) => { setSearch(e.target.value); setPage(1); }} />
          <label className="check"><input type="checkbox" checked={onlyMissing} onChange={(e) => { setOnlyMissing(e.target.checked); setPage(1); }} /> Seulement les stocks manquants</label>
        </div>
        {res.status === "loading" && !d && <Loading />}
        {res.status === "error" && <ErrorBox error={res.error} onRetry={res.reload} />}
        {d && d.total === 0 && (
          <Empty icon="🗃️" title="Aucun produit" action={<button className="btn primary" onClick={() => go("importer")}>Importer mes ventes</button>}>
            Le catalogue se remplit à l'import de vos ventes.
          </Empty>
        )}
        {d && d.total > 0 && (
          <>
            <table className="table">
              <thead><tr><th>Produit</th><th className="num">En rayon</th><th className="num">Déjà commandé</th><th /></tr></thead>
              <tbody>{d.items.map((it) => <Row key={`${it.sku}-${it.on_hand}-${it.on_order}`} item={it} editable={editable} onSaved={res.reload} />)}</tbody>
            </table>
            <div className="table-foot">
              <span className="muted">{fmt(d.total)} produits</span>
              <Pagination page={page} pages={Math.ceil(d.total / PAGE_SIZE)} onChange={setPage} />
            </div>
          </>
        )}
      </Card>
    </Page>
  );
}
