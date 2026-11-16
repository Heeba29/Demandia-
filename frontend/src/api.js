const BASE = "/api";
const TOKEN_KEY = "demandia_token";

export const getToken = () => {
  try { return localStorage.getItem(TOKEN_KEY); } catch { return null; }
};
export const setToken = (token) => {
  try { token ? localStorage.setItem(TOKEN_KEY, token) : localStorage.removeItem(TOKEN_KEY); } catch { /* stockage indisponible */ }
};

export class ApiError extends Error {
  constructor(status, detail) {
    super(detail);
    this.status = status;
    this.detail = detail;
  }
}

async function request(method, path, { params, json, body } = {}) {
  const url = new URL(BASE + path, window.location.origin);
  Object.entries(params || {}).forEach(([k, v]) => {
    if (v !== undefined && v !== null && v !== "") url.searchParams.set(k, v);
  });
  const headers = {};
  const token = getToken();
  if (token) headers.Authorization = `Bearer ${token}`;
  if (json) headers["Content-Type"] = "application/json";
  let res;
  try {
    res = await fetch(url, { method, headers, body: json ? JSON.stringify(json) : body });
  } catch {
    throw new ApiError(0, "Impossible de joindre le serveur DemandIA. Vérifiez qu'il est démarré (uvicorn).");
  }
  if (!res.ok) {
    let detail = res.statusText;
    try {
      const d = await res.json();
      detail = typeof d.detail === "string" ? d.detail : JSON.stringify(d.detail);
    } catch { /* réponse sans JSON */ }
    if (res.status === 401 && token) {               // session expirée ou accès retiré
      setToken(null);
      window.dispatchEvent(new Event("demandia:logout"));
    }
    throw new ApiError(res.status, detail);
  }
  return res;
}

export const get = async (path, params) => (await request("GET", path, { params })).json();
export const put = async (path, json) => (await request("PUT", path, { json })).json();
export const patch = async (path, json) => (await request("PATCH", path, { json })).json();
export const post = async (path, json) => (await request("POST", path, { json })).json();
export const del = async (path) => { await request("DELETE", path); return null; };

export async function upload(path, file, fields = {}) {
  const form = new FormData();
  form.append("file", file);
  Object.entries(fields).forEach(([k, v]) => form.append(k, v));
  return (await request("POST", path, { body: form })).json();
}

export async function download(path, params, filename) {
  const res = await request("GET", path, { params });
  const blob = await res.blob();
  const link = document.createElement("a");
  link.href = URL.createObjectURL(blob);
  link.download = filename;
  link.click();
  URL.revokeObjectURL(link.href);
}
