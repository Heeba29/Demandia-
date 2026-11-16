import { useEffect, useRef, useState } from "react";
import { get, upload } from "../api.js";
import { fmt, dateLong } from "../format.js";
import { Card, Empty, ErrorBox, Loading, Metric, Notice, Page, Spinner, useToast } from "../ui.jsx";
import { useApi } from "../hooks.js";

const PROBLEMS = [
  ["factures_annulees", "Factures annulées", "Retours et annulations : retirées des ventes."],
  ["quantites_negatives", "Quantités négatives", "Corrections de stock ou retours : retirées."],
  ["prix_nuls_ou_negatifs", "Prix nuls ou négatifs", "Cadeaux ou erreurs de saisie : retirés."],
  ["client_manquant", "Clients non identifiés", "Gardés pour les prévisions, exclus de la segmentation clients."],
  ["codes_non_produits", "Lignes hors produits", "Frais de port, ajustements, etc. : retirés."],
  ["doublons_exacts", "Doublons", "Lignes enregistrées deux fois : une seule est gardée."],
  ["dates_invalides", "Dates invalides", "Lignes sans date lisible : retirées."],
];

export function QualityReport() {
  const q = useApi("/quality");
  if (q.status === "loading") return <Loading text="Chargement du rapport…" />;
  if (q.status === "empty") return <Empty icon="🧾" title="Pas encore de rapport">Importez un fichier pour voir la qualité de vos données.</Empty>;
  if (q.status === "error") return <ErrorBox error={q.error} onRetry={q.reload} />;
  const { data, saved_at: savedAt } = q.data;
  const r = data.qualite;
  const ratio = r.lignes_total ? data.lignes_conservees / r.lignes_total : 0;
  return (
    <div className="report">
      <Card className="score">
        <div className="score-num">{fmt(ratio * 100)} %</div>
        <div>
          <h3>de vos lignes sont exploitables</h3>
          <p className="muted">Import du {dateLong(savedAt)} · {fmt(data.lignes_conservees)} lignes gardées sur {fmt(r.lignes_total)}.</p>
        </div>
      </Card>
      <div className="metrics">
        <Metric label="Produits" value={fmt(r.produits_distincts)} />
        <Metric label="Clients identifiés" value={fmt(r.clients_distincts)} />
        <Metric label="Semaines d'historique" value={fmt(data.semaines)} />
        <Metric label="Période" value={`${r.periode[0].slice(0, 10)} → ${r.periode[1].slice(0, 10)}`} />
      </div>
      <h3 className="section-title">Ce que nous avons détecté</h3>
      <Card>
        {PROBLEMS.map(([key, label, why]) => {
          const n = r[key] ?? 0;
          const share = r.lignes_total ? n / r.lignes_total : 0;
          return (
            <div className="problem" key={key}>
              <div className="problem-head"><strong>{label}</strong><span>{fmt(n)} lignes · {fmt(share * 100, 1)} %</span></div>
              <div className="bar"><div className="bar-fill" style={{ width: `${Math.min(100, share * 100 * 3)}%` }} /></div>
              <div className="muted small">{why}</div>
            </div>
          );
        })}
      </Card>
    </div>
  );
}

const cleanMessage = (m) => (m || "").replace(/^\w*(Error|Exception): /, "");

function StepRow({ label, job, waiting }) {
  const state = !job ? (waiting ? "wait" : "todo") : ["en cours", "en attente"].includes(job.status) ? "run" : job.status === "réussi" ? "ok" : "fail";
  return (
    <div className={`progress-step ${state}`}>
      <span className="progress-icon">{state === "run" ? <Spinner /> : state === "ok" ? "✓" : state === "fail" ? "✕" : "○"}</span>
      <div><strong>{label}</strong>{state === "fail" && <div className="small">{cleanMessage(job.message)}</div>}</div>
    </div>
  );
}

export default function Import() {
  const toast = useToast();
  const input = useRef(null);
  const [file, setFile] = useState(null);
  const [drag, setDrag] = useState(false);
  const [phase, setPhase] = useState("idle"); // idle | uploading | running | done | failed
  const [baseId, setBaseId] = useState(0);
  const [jobs, setJobs] = useState([]);
  const [refresh, setRefresh] = useState(0);
  const [mode, setMode] = useState("replace");

  const pick = (f) => {
    if (!f) return;
    if (!/\.(csv|xlsx|xls)$/i.test(f.name)) { toast("Format non supporté : choisissez un fichier CSV ou Excel.", "error"); return; }
    setFile(f);
  };

  async function submit() {
    setPhase("uploading");
    try {
      const before = await get("/jobs", { limit: 1 });
      await upload("/imports", file, { mode });
      setBaseId(before[0]?.id ?? 0);
      setJobs([]);
      setPhase("running");
    } catch (e) {
      setPhase("idle");
      toast(e.detail || "Échec de l'envoi.", "error");
    }
  }

  useEffect(() => {
    if (phase !== "running") return undefined;
    let stop = false;
    let timer;
    const t0 = Date.now();
    const tick = async () => {
      try {
        const list = await get("/jobs", { limit: 10 });
        if (stop) return;
        const fresh = list.filter((j) => j.id > baseId);
        setJobs(fresh);
        const imp = fresh.find((j) => j.name === "import_ventes");
        const calc = fresh.find((j) => j.name === "recalcul_nocturne");
        if (imp?.status === "échec") { setPhase("failed"); return; }
        if (calc && calc.status !== "en cours") {
          setPhase(calc.status === "réussi" ? "done" : "failed");
          if (calc.status === "réussi") { setRefresh((n) => n + 1); toast("Import terminé : vos prévisions sont à jour."); }
          return;
        }
      } catch { /* on réessaie au prochain tour */ }
      if (Date.now() - t0 > 20 * 60 * 1000) { setPhase("failed"); return; }
      timer = setTimeout(tick, 2500);
    };
    timer = setTimeout(tick, 1500);
    return () => { stop = true; clearTimeout(timer); };
  }, [phase, baseId, toast]);

  const imp = jobs.find((j) => j.name === "import_ventes");
  const calc = jobs.find((j) => j.name === "recalcul_nocturne");
  const busy = phase === "uploading" || phase === "running";

  return (
    <Page title="Importer mes ventes" subtitle="Envoyez votre historique : nous vérifions sa qualité, le nettoyons, puis calculons vos prévisions.">
      <Card>
        <div className={`dropzone ${drag ? "drag" : ""}`} role="button" tabIndex={0}
             onClick={() => !busy && input.current.click()}
             onKeyDown={(e) => e.key === "Enter" && !busy && input.current.click()}
             onDragOver={(e) => { e.preventDefault(); setDrag(true); }}
             onDragLeave={() => setDrag(false)}
             onDrop={(e) => { e.preventDefault(); setDrag(false); !busy && pick(e.dataTransfer.files[0]); }}>
          <div className="dz-icon">📄</div>
          {file ? <><strong>{file.name}</strong><span className="muted">{fmt(file.size / 1024 / 1024, 1)} Mo</span></>
                : <><strong>Glissez votre fichier ici</strong><span className="muted">ou cliquez pour le choisir (CSV ou Excel)</span></>}
          <input ref={input} type="file" accept=".csv,.xlsx,.xls" hidden onChange={(e) => pick(e.target.files[0])} />
        </div>
        <div className="muted small">
          <strong>Un fichier de ventes : une ligne par article vendu.</strong> Colonnes obligatoires : Facture (Invoice),
          Code produit (StockCode), Quantité (Quantity), Date (InvoiceDate), Prix (Price). Facultatives : Description,
          Client (Customer ID), Pays. Les noms français, les points-virgules, les virgules décimales et les dates JJ/MM/AAAA sont acceptés.
          N'importez pas un fichier exporté depuis DemandIA (listes de clients ou de commandes).
        </div>
        <div className="mode-choice" role="radiogroup" aria-label="Mode d'import">
          <label><input type="radio" name="mode" checked={mode === "replace"} onChange={() => setMode("replace")} /> Remplacer mon historique par ce fichier</label>
          <label><input type="radio" name="mode" checked={mode === "append"} onChange={() => setMode("append")} /> Ajouter ce fichier à mon historique (sans doublons)</label>
        </div>
        <button className="btn primary" disabled={!file || busy} onClick={submit}>
          {busy ? "Traitement en cours…" : "Analyser et importer"}
        </button>
      </Card>

      {phase !== "idle" && (
        <Card>
          <h3>Avancement</h3>
          <StepRow label="Fichier envoyé" job={{ status: "réussi" }} />
          <StepRow label="Contrôle qualité et nettoyage" job={imp} waiting />
          <StepRow label="Calcul des prévisions" job={calc} waiting={imp?.status === "réussi"} />
          {phase === "running" && <Notice>Les gros fichiers Excel peuvent prendre plusieurs minutes. Vous pouvez rester sur cette page.</Notice>}
          {phase === "failed" && <Notice kind="error">L'import a échoué. Importez ici votre fichier de ventes d'origine, pas un fichier exporté depuis DemandIA.</Notice>}
        </Card>
      )}

      <h2 className="section-title">Rapport de qualité du dernier import</h2>
      <QualityReport key={refresh} />
    </Page>
  );
}
