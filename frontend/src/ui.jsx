import { createContext, useCallback, useContext, useState } from "react";
import { go } from "./hooks.js";

export const PlanContext = createContext({ plan: null, reloadPlan: () => {} });
export const usePlan = () => useContext(PlanContext).plan;

const ToastContext = createContext(() => {});
export const useToast = () => useContext(ToastContext);

export function ToastProvider({ children }) {
  const [items, setItems] = useState([]);
  const push = useCallback((message, kind = "ok") => {
    const id = Math.random().toString(36).slice(2);
    setItems((list) => [...list, { id, message, kind }]);
    setTimeout(() => setItems((list) => list.filter((t) => t.id !== id)), 5000);
  }, []);
  return (
    <ToastContext.Provider value={push}>
      {children}
      <div className="toasts" role="status">
        {items.map((t) => (
          <div key={t.id} className={`toast ${t.kind}`}>{t.message}</div>
        ))}
      </div>
    </ToastContext.Provider>
  );
}

export function Page({ title, subtitle, actions, children }) {
  return (
    <section className="page">
      <header className="page-head">
        <div>
          <h1>{title}</h1>
          {subtitle && <p className="subtitle">{subtitle}</p>}
        </div>
        {actions && <div className="page-actions">{actions}</div>}
      </header>
      {children}
    </section>
  );
}

export const Card = ({ className = "", children }) => <div className={`card ${className}`}>{children}</div>;

export function Metric({ label, value, hint, tone }) {
  return (
    <div className={`metric ${tone || ""}`}>
      <div className="metric-label">{label}</div>
      <div className="metric-value">{value}</div>
      {hint && <div className="metric-hint">{hint}</div>}
    </div>
  );
}

export const Spinner = () => <span className="spinner" aria-label="Chargement" />;

export const Loading = ({ text = "Chargement…" }) => (
  <div className="loading"><Spinner /> {text}</div>
);

export function ErrorBox({ error, onRetry }) {
  return (
    <div className="notice error">
      <strong>Un problème est survenu.</strong>
      <div>{error?.detail || error?.message || "Erreur inconnue."}</div>
      {onRetry && <button className="btn" onClick={onRetry}>Réessayer</button>}
    </div>
  );
}

export const Notice = ({ kind = "info", children }) => <div className={`notice ${kind}`}>{children}</div>;

export function Empty({ icon = "📭", title, children, action }) {
  return (
    <div className="empty">
      <div className="empty-icon">{icon}</div>
      <h3>{title}</h3>
      <p>{children}</p>
      {action}
    </div>
  );
}

export function CopyButton({ text, label = "Copier" }) {
  const [done, setDone] = useState(false);
  const copy = async () => {
    try { await navigator.clipboard.writeText(text); } catch { /* presse-papiers indisponible */ }
    setDone(true);
    setTimeout(() => setDone(false), 2000);
  };
  return <button className="btn small" onClick={copy}>{done ? "Copié ✓" : label}</button>;
}

export function Locked({ feature, detail }) {
  if (/rôle/.test(detail || "")) {
    return (
      <div className="card locked">
        <div className="locked-icon">🔐</div>
        <h2>{feature} : non accessible avec votre rôle</h2>
        <p>{detail}</p>
        <p className="muted">Demandez à un administrateur de votre organisation de modifier vos droits.</p>
      </div>
    );
  }
  return (
    <div className="card locked">
      <div className="locked-icon">🔒</div>
      <h2>{feature} : réservé au plan Pro</h2>
      <p>{detail}</p>
      <ul>
        <li>Jusqu'à 10 000 produits et prévisions à 12 semaines</li>
        <li>Propositions de commande avec stock de sécurité</li>
        <li>Segmentation des clients et exports CSV</li>
      </ul>
      <button className="btn primary" onClick={() => go("compte")}>Découvrir le plan Pro</button>
    </div>
  );
}

const CHIP_CLASS = {
  Urgent: "danger", "À commander": "warn", "Stock inconnu": "muted", OK: "good",
  réussi: "good", échec: "danger", "en cours": "info",
};
export const Chip = ({ children }) => <span className={`chip ${CHIP_CLASS[children] || "muted"}`}>{children}</span>;

export function Modal({ title, onClose, children }) {
  return (
    <div className="overlay" onClick={onClose}>
      <div className="modal" role="dialog" aria-label={title} onClick={(e) => e.stopPropagation()}>
        <header><h2>{title}</h2><button className="icon-btn" onClick={onClose} aria-label="Fermer">✕</button></header>
        {children}
      </div>
    </div>
  );
}

export function Drawer({ title, onClose, children }) {
  return (
    <div className="overlay" onClick={onClose}>
      <aside className="drawer" role="dialog" aria-label={title} onClick={(e) => e.stopPropagation()}>
        <header><h2>{title}</h2><button className="icon-btn" onClick={onClose} aria-label="Fermer">✕</button></header>
        {children}
      </aside>
    </div>
  );
}

export function Pagination({ page, pages, onChange }) {
  if (pages <= 1) return null;
  return (
    <div className="pagination">
      <button className="btn" disabled={page <= 1} onClick={() => onChange(page - 1)}>← Précédent</button>
      <span>Page {page} sur {pages}</span>
      <button className="btn" disabled={page >= pages} onClick={() => onChange(page + 1)}>Suivant →</button>
    </div>
  );
}
