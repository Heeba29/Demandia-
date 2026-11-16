import { useState } from "react";
import { useAuth } from "../auth.jsx";
import { go, useApi } from "../hooks.js";
import { Loading, Notice } from "../ui.jsx";

export default function AcceptInvite({ token }) {
  const { acceptInvitation } = useAuth();
  const info = useApi(token ? `/auth/invitations/${encodeURIComponent(token)}` : null);
  const [form, setForm] = useState({ full_name: "", password: "" });
  const [error, setError] = useState(null);
  const [busy, setBusy] = useState(false);

  async function submit(e) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await acceptInvitation({ token, password: form.password, full_name: form.full_name || null });
      go("accueil");
    } catch (err) {
      setError(err.detail);
    } finally {
      setBusy(false);
    }
  }

  const d = info.data;
  return (
    <div className="auth-screen">
      <div className="auth-card">
        <div className="brand">📦 DemandIA</div>
        {info.status === "loading" && <Loading />}
        {info.status === "empty" && (
          <>
            <Notice kind="error">Cette invitation est invalide ou a expiré. Demandez-en une nouvelle à votre administrateur.</Notice>
            <button className="btn" onClick={() => go("connexion")}>Aller à la connexion</button>
          </>
        )}
        {d && (
          <>
            <h2>Vous êtes invité(e) à rejoindre « {d.org_name} »</h2>
            <p className="muted">Invitation pour <strong>{d.email}</strong>. {d.account_exists
              ? "Vous avez déjà un compte : saisissez votre mot de passe pour rejoindre cette organisation."
              : "Choisissez un nom et un mot de passe pour créer votre accès."}</p>
            <form onSubmit={submit} className="auth-form">
              {!d.account_exists && (
                <label className="field"><span>Votre nom</span><input className="search" value={form.full_name} onChange={(e) => setForm({ ...form, full_name: e.target.value })} required /></label>
              )}
              <label className="field"><span>Mot de passe</span>
                <input className="search" type="password" minLength={d.account_exists ? undefined : 8} value={form.password}
                       onChange={(e) => setForm({ ...form, password: e.target.value })} required />
              </label>
              {error && <Notice kind="error">{error}</Notice>}
              <button className="btn primary" type="submit" disabled={busy}>{busy ? "Patientez…" : "Rejoindre l'organisation"}</button>
            </form>
          </>
        )}
      </div>
    </div>
  );
}
