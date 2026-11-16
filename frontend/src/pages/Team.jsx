import { useState } from "react";
import { del, patch, post } from "../api.js";
import { useAuth } from "../auth.jsx";
import { useApi } from "../hooks.js";
import { Card, Chip, CopyButton, ErrorBox, Loading, Notice, Page, useToast } from "../ui.jsx";

const ROLES = { owner: "Propriétaire", admin: "Administrateur", member: "Membre" };
const PROFILES = { acheteur: "Acheteur (prévisions, commandes)", commercial: "Responsable commercial (clients, exports)", lecture: "Lecture seule (tout voir)" };
const INVITE_STATUS = { "en attente": "info", "acceptée": "good", "révoquée": "muted", "expirée": "muted" };
const dateTime = (iso) => (iso ? new Date(iso).toLocaleString("fr-FR", { dateStyle: "short", timeStyle: "short" }) : "jamais");

function Members() {
  const { me, can } = useAuth();
  const toast = useToast();
  const res = useApi("/org/members");

  const run = (fn) => async () => {
    try { await fn(); res.reload(); } catch (e) { toast(e.detail, "error"); }
  };

  return (
    <Card>
      <h2>Membres</h2>
      {res.status === "loading" && !res.data && <Loading />}
      {res.status === "error" && <ErrorBox error={res.error} onRetry={res.reload} />}
      {res.data && (
        <table className="table">
          <thead><tr><th>Nom</th><th>Rôle</th><th>Profil</th><th /></tr></thead>
          <tbody>
            {res.data.map((m) => {
              const self = m.user_id === me.user?.id;
              return (
                <tr key={m.user_id}>
                  <td><strong>{m.full_name}</strong>{self && <> <Chip>vous</Chip></>}<div className="muted small">{m.email}</div></td>
                  <td>
                    {can("manage_roles") ? (
                      <select value={m.role} aria-label={`Rôle de ${m.full_name}`}
                              onChange={(e) => run(() => patch(`/org/members/${m.user_id}`, { role: e.target.value }))()}>
                        {Object.entries(ROLES).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
                      </select>
                    ) : ROLES[m.role]}
                  </td>
                  <td>
                    {m.role !== "member" ? <span className="muted">—</span> : can("manage_roles") ? (
                      <select value={m.profile || "lecture"} aria-label={`Profil de ${m.full_name}`}
                              onChange={(e) => run(() => patch(`/org/members/${m.user_id}`, { profile: e.target.value }))()}>
                        {Object.entries(PROFILES).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
                      </select>
                    ) : PROFILES[m.profile]}
                  </td>
                  <td className="num">
                    {!self && (m.role !== "owner" || can("manage_roles")) && (
                      <button className="btn small" onClick={() => window.confirm(`Retirer ${m.full_name} de l'organisation ?`) && run(() => del(`/org/members/${m.user_id}`))()}>Retirer</button>
                    )}
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      )}
      <p className="muted small">Propriétaire : tout, y compris le plan et les rôles. Administrateur : imports, réglages produits, équipe et clés d'API.
        Membre : Acheteur (prévisions et commandes), Responsable commercial (segments clients et exports) ou lecture seule.</p>
    </Card>
  );
}

function Invitations() {
  const { can } = useAuth();
  const toast = useToast();
  const list = useApi("/org/invitations");
  const [form, setForm] = useState({ email: "", role: "member", profile: "acheteur" });
  const [last, setLast] = useState(null);
  const [busy, setBusy] = useState(false);

  async function send(e) {
    e.preventDefault();
    setBusy(true);
    try {
      const r = await post("/org/invitations", { email: form.email, role: form.role, profile: form.role === "member" ? form.profile : null });
      setLast(r);
      setForm({ ...form, email: "" });
      list.reload();
    } catch (err) {
      toast(err.detail, "error");
    } finally {
      setBusy(false);
    }
  }

  return (
    <Card>
      <h2>Inviter un collègue</h2>
      <form className="inline-form" onSubmit={send}>
        <input className="search" type="email" placeholder="collegue@entreprise.com" value={form.email} required
               onChange={(e) => setForm({ ...form, email: e.target.value })} />
        <select value={form.role} onChange={(e) => setForm({ ...form, role: e.target.value })} aria-label="Rôle">
          <option value="member">Membre</option>
          {can("manage_roles") && <option value="admin">Administrateur</option>}
        </select>
        {form.role === "member" && (
          <select value={form.profile} onChange={(e) => setForm({ ...form, profile: e.target.value })} aria-label="Profil">
            {Object.entries(PROFILES).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
          </select>
        )}
        <button className="btn primary" type="submit" disabled={busy}>Envoyer l'invitation</button>
      </form>
      {last && (
        <Notice kind={last.email_sent ? "info" : "warn"}>
          {last.email_sent ? `Un e-mail a été envoyé à ${last.email}.` : "L'e-mail n'a pas pu être envoyé (SMTP non configuré) : transmettez ce lien vous-même."}
          <div className="link-row"><code>{last.invite_url}</code><CopyButton text={last.invite_url} label="Copier le lien" /></div>
          <small>Valable 7 jours.</small>
        </Notice>
      )}
      {list.data?.length > 0 && (
        <table className="table">
          <thead><tr><th>Adresse</th><th>Rôle</th><th>Statut</th><th /></tr></thead>
          <tbody>
            {list.data.map((i) => (
              <tr key={i.id}>
                <td>{i.email}</td>
                <td>{ROLES[i.role]}{i.profile ? ` · ${i.profile}` : ""}</td>
                <td><span className={`chip ${INVITE_STATUS[i.status]}`}>{i.status}</span></td>
                <td className="num">
                  {i.status === "en attente" && (
                    <button className="btn small" onClick={async () => { await del(`/org/invitations/${i.id}`); list.reload(); }}>Annuler</button>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </Card>
  );
}

function ApiKeys() {
  const toast = useToast();
  const list = useApi("/org/api-keys");
  const [form, setForm] = useState({ name: "", role: "member" });
  const [created, setCreated] = useState(null);

  async function create(e) {
    e.preventDefault();
    try {
      const r = await post("/org/api-keys", { name: form.name, role: form.role, profile: form.role === "member" ? "lecture" : null });
      setCreated(r);
      setForm({ ...form, name: "" });
      list.reload();
    } catch (err) {
      toast(err.detail, "error");
    }
  }

  return (
    <Card>
      <h2>Clés d'API</h2>
      <p className="muted">Pour connecter un autre logiciel (boutique en ligne, caisse, tableur…) sans mot de passe. La clé s'envoie dans l'en-tête <code>X-API-Key</code>.</p>
      <form className="inline-form" onSubmit={create}>
        <input className="search" placeholder="Nom (ex. Connecteur boutique)" value={form.name} required
               onChange={(e) => setForm({ ...form, name: e.target.value })} />
        <select value={form.role} onChange={(e) => setForm({ ...form, role: e.target.value })} aria-label="Droits de la clé">
          <option value="member">Lecture seule</option>
          <option value="admin">Peut aussi importer des ventes</option>
        </select>
        <button className="btn primary" type="submit">Créer la clé</button>
      </form>
      {created && (
        <Notice kind="warn">
          <strong>Copiez cette clé maintenant : elle ne sera plus jamais affichée.</strong>
          <div className="link-row"><code>{created.key}</code><CopyButton text={created.key} /></div>
          <small>Exemple : <code>curl -H "X-API-Key: {created.key.slice(0, 12)}…" http://localhost:8000/products</code></small>
        </Notice>
      )}
      {list.data?.length > 0 && (
        <table className="table">
          <thead><tr><th>Nom</th><th>Clé</th><th>Droits</th><th>Dernière utilisation</th><th /></tr></thead>
          <tbody>
            {list.data.map((k) => (
              <tr key={k.id}>
                <td>{k.name}</td>
                <td><code>{k.preview}</code></td>
                <td>{k.role === "admin" ? "Import" : "Lecture"}</td>
                <td>{k.revoked ? <span className="chip muted">révoquée</span> : dateTime(k.last_used_at)}</td>
                <td className="num">
                  {!k.revoked && <button className="btn small" onClick={async () => { await del(`/org/api-keys/${k.id}`); list.reload(); }}>Révoquer</button>}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </Card>
  );
}

export default function Team() {
  return (
    <Page title="Équipe et accès" subtitle="Qui a accès à votre organisation, et avec quels droits.">
      <Members />
      <Invitations />
      <ApiKeys />
    </Page>
  );
}
