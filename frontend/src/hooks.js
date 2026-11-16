import { useCallback, useEffect, useState } from "react";
import { get } from "./api.js";

/** Charge une URL de l'API. status : idle | loading | ok | locked (403) | empty (404) | error */
export function useApi(path, params) {
  const [state, setState] = useState({ status: path ? "loading" : "idle", data: null, error: null });
  const [tick, setTick] = useState(0);
  const key = JSON.stringify([path, params ?? null]);

  useEffect(() => {
    if (!path) {
      setState({ status: "idle", data: null, error: null });
      return undefined;
    }
    let cancelled = false;
    setState((s) => ({ ...s, status: "loading" }));
    get(path, params).then(
      (data) => !cancelled && setState({ status: "ok", data, error: null }),
      (error) =>
        !cancelled &&
        setState({
          status: error.status === 403 ? "locked" : error.status === 404 ? "empty" : "error",
          data: null,
          error,
        }),
    );
    return () => {
      cancelled = true;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [key, tick]);

  const reload = useCallback(() => setTick((t) => t + 1), []);
  return { ...state, reload };
}

export function useDebounced(value, ms = 300) {
  const [v, setV] = useState(value);
  useEffect(() => {
    const t = setTimeout(() => setV(value), ms);
    return () => clearTimeout(t);
  }, [value, ms]);
  return v;
}

function parseHash() {
  const h = window.location.hash.replace(/^#\/?/, "");
  const [page, ...rest] = h.split("/");
  const arg = rest.join("/");
  return { page: page || "accueil", arg: arg ? decodeURIComponent(arg) : null };
}

export function useRoute() {
  const [route, setRoute] = useState(parseHash);
  useEffect(() => {
    const onChange = () => setRoute(parseHash());
    window.addEventListener("hashchange", onChange);
    return () => window.removeEventListener("hashchange", onChange);
  }, []);
  return route;
}

export const go = (page, arg) => {
  window.location.hash = `#/${page}${arg ? "/" + encodeURIComponent(arg) : ""}`;
};
