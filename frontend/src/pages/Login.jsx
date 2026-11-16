import { useState } from "react";
import { useAuth } from "../auth.jsx";
import { go } from "../hooks.js";
import { Notice } from "../ui.jsx";

export default function Login({ mode = "connexion" }) {
  const { login, register } = useAuth();
  const [tab, setTab] = useState(mode);
  const [form, setForm] = useState({ email: "", password: "", full_name: "", organization_name: "" });
  const [error, setError] = useState(null);
  const [busy, setBusy] = useState(false);
  const set = (k) => (e) => setForm({ ...form, [k]: e.target.value });

  async function submit(e) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      if (tab === "connexion") await login(form.email, form.password);
      else await register(form);
      go("accueil");
    } catch (err) {
      setError(err.detail || "Une erreur est survenue.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="auth-screen">
      <div className="auth-card">
        <div className="brand">📦 DemandIA</div>
        <p className="muted">Prévoyez vos ventes, commandez juste ce qu'il faut, ciblez vos clients.</p>
        <div className="seg-toggle" role="tablist">
          <button className={`toggle ${tab === "connexion" ? "active" : ""}`} onClick={() => setTab("connexion")}>Se connecter</button>
          <button className={`toggle ${tab === "inscription" ? "active" : ""}`} onClick={() => setTab("inscription")}>Créer mon organisation</button>
        </div>
        <form onSubmit={submit} className="auth-form">
          {tab === "inscription" && (
            <>
              <label className="field"><span>Votre nom</span><input className="search" value={form.full_name} onChange={set("full_name")} required /></label>
              <label className="field"><span>Nom de votre entreprise</span><input className="search" value={form.organization_name} onChange={set("organization_name")} placeholder="Ma boutique" /></label>
            </>
          )}
          <label className="field"><span>Adresse e-mail</span><input className="search" type="email" autoComplete="email" value={form.email} onChange={set("email")} required /></label>
          <label className="field"><span>Mot de passe</span>
            <input className="search" type="password" autoComplete={tab === "connexion" ? "current-password" : "new-password"}
                   value={form.password} onChange={set("password")} minLength={tab === "inscription" ? 8 : undefined} required />
            {tab === "inscription" && <small className="muted">8 caractères minimum.</small>}
          </label>
          {error && <Notice kind="error">{error}</Notice>}
          <button className="btn primary" type="submit" disabled={busy}>
            {busy ? "Patientez…" : tab === "connexion" ? "Se connecter" : "Créer mon compte"}
          </button>
        </form>
        {tab === "inscription" && <p className="muted small">Vous démarrez avec le plan Gratuit et devenez propriétaire de l'organisation. Vous pourrez ensuite inviter vos collègues.</p>}
      </div>
    </div>
  );
}
