import { createContext, useCallback, useContext, useEffect, useMemo, useState } from "react";
import { get, getToken, post, setToken } from "./api.js";
import { go } from "./hooks.js";

const AuthContext = createContext(null);
export const useAuth = () => useContext(AuthContext);

export function AuthProvider({ children }) {
  const [state, setState] = useState({ status: getToken() ? "loading" : "anonymous", me: null, error: null });

  const load = useCallback(async () => {
    try {
      const me = await get("/auth/me");
      setState({ status: "authenticated", me, error: null });
    } catch (error) {
      if (error.status === 401 || error.status === 403) {
        setToken(null);
        setState({ status: "anonymous", me: null, error: null });
      } else {
        setState({ status: "error", me: null, error });
      }
    }
  }, []);

  useEffect(() => {
    if (getToken()) load();
    const onLogout = () => setState({ status: "anonymous", me: null, error: null });
    window.addEventListener("demandia:logout", onLogout);
    return () => window.removeEventListener("demandia:logout", onLogout);
  }, [load]);

  const authenticate = useCallback(async (path, body) => {
    const r = await post(path, body);
    setToken(r.access_token);
    await load();
  }, [load]);

  const value = useMemo(() => ({
    ...state,
    login: (email, password) => authenticate("/auth/login", { email, password }),
    register: (data) => authenticate("/auth/register", data),
    acceptInvitation: (data) => authenticate("/auth/accept-invitation", data),
    switchOrg: async (orgId) => {
      const r = await post("/auth/switch", { org_id: Number(orgId) });
      setToken(r.access_token);
      await load();
      go("accueil");
    },
    logout: () => { setToken(null); setState({ status: "anonymous", me: null, error: null }); go("connexion"); },
    reload: load,
    can: (action) => Boolean(state.me?.permissions?.includes(action)),
  }), [state, authenticate, load]);

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}
