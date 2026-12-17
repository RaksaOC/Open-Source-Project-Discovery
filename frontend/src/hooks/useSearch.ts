"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { DEFAULT_METHOD, isMethod, type DataSource, type Method, type SearchView } from "@/domain/search";
import { DEFAULT_SOURCE, ServiceError, servicesFor } from "@/services";

/** The method a search uses when the URL names none: the server's default (BM25 when hybrid isn't loaded). */
const serverDefault = new Map<DataSource, Promise<Method | null>>();
function defaultMethod(src: DataSource): Promise<Method> {
  if (!serverDefault.has(src)) serverDefault.set(src, servicesFor(src).health.check().then((h) => h.defaultMethod, () => null));
  return serverDefault.get(src)!.then((m) => m ?? DEFAULT_METHOD);
}

export interface SearchError {
  kind: "offline" | "unavailable" | "invalid" | "failed";
  message: string;
}

export function toSearchError(e: unknown): SearchError {
  if (e instanceof ServiceError) return { kind: e.kind === "server" || e.kind === "conflict" ? "failed" : e.kind, message: e.message };
  return { kind: "failed", message: "Search failed. Try again." };
}

const SOURCE_KEY = "ir-source";
const TYPE_DELAY = 450; // ms after the last keystroke

function readUrl() {
  const u = new URLSearchParams(window.location.search);
  const m = u.get("m");
  const q = u.get("q") ?? "";
  return { q, method: isMethod(m) ? m : null, popular: u.get("p") === "1", all: !q && u.has("all") };
}

/** "/" start screen · "/?all" the whole corpus · "/?q=…&m=…" a search (&p=1 with popularity) */
function writeUrl(q: string, method: Method, popular: boolean, replace: boolean, all = false) {
  const u = new URLSearchParams();
  if (q) u.set("q", q);
  if (q) u.set("m", method);
  if (q && popular) u.set("p", "1");
  const url = q ? `/?${u}` : all ? "/?all" : "/";
  if (replace) history.replaceState(null, "", url);
  else history.pushState(null, "", url);
}

/** Always the live API: the footer's source switch is gone, so an old saved "preview" choice is ignored. */
function readSource(): DataSource {
  return DEFAULT_SOURCE;
}

/**
 * Everything the search page needs: the text in the box, the submitted query, the ranking
 * method, the data source and the latest response. The query and method live in the URL
 * (?q=…&m=…, or ?all for the whole corpus), so links and back/forward work.
 */
export function useSearch() {
  const [ready, setReady] = useState(false);
  const [input, setInput] = useState("");
  const [query, setQuery] = useState("");
  const [browsing, setBrowsing] = useState(false); // no query, showing the whole corpus
  const [method, setMethodState] = useState<Method>(DEFAULT_METHOD);
  const [popular, setPopularState] = useState(false); // mix stars, forks and PageRank into the order
  const [source, setSourceState] = useState<DataSource>(DEFAULT_SOURCE);
  const [res, setRes] = useState<SearchView | null>(null);
  const [error, setError] = useState<SearchError | null>(null);
  const [loading, setLoading] = useState(false);
  const request = useRef(0);
  const typing = useRef<number | undefined>(undefined);
  const current = useRef({ query: "", browsing: false });
  current.current = { query, browsing };

  const run = useCallback(async (q: string, m: Method, pop: boolean, src: DataSource) => {
    const id = ++request.current;
    setLoading(true);
    setError(null);
    try {
      const r = await servicesFor(src).search.search(q, m, { popular: pop });
      if (id === request.current) setRes(r);
    } catch (e) {
      if (id !== request.current) return;
      setRes(null);
      setError(toSearchError(e));
    } finally {
      if (id === request.current) setLoading(false);
    }
  }, []);

  // first load and back/forward: take the query from the URL
  useEffect(() => {
    const src = readSource();
    setSourceState(src);
    const apply = async () => {
      const u = readUrl();
      const m = u.method ?? (await defaultMethod(readSource()));
      setInput(u.q);
      setQuery(u.q);
      setBrowsing(u.all);
      setMethodState(m);
      setPopularState(u.popular);
      if (u.q) run(u.q, m, u.popular, readSource());
      else {
        request.current++;
        setRes(null);
        setError(null);
        setLoading(false);
      }
    };
    const onPop = () => void apply();
    apply().then(() => setReady(true));
    window.addEventListener("popstate", onPop);
    return () => {
      window.removeEventListener("popstate", onPop);
      window.clearTimeout(typing.current);
    };
  }, [run]);

  /** The whole corpus: what an empty or cleared search box shows. `replace` keeps typing out of the history. */
  const browse = (replace = false) => {
    window.clearTimeout(typing.current);
    request.current++;
    setInput("");
    setQuery("");
    setBrowsing(true);
    setRes(null);
    setError(null);
    setLoading(false);
    writeUrl("", method, popular, replace, true);
    window.scrollTo({ top: 0 });
  };

  const submit = (q: string, replace = false) => {
    window.clearTimeout(typing.current);
    const t = q.trim();
    if (!t) return browse(replace);
    setInput(t);
    setQuery(t);
    setBrowsing(false);
    setRes(null);
    writeUrl(t, method, popular, replace);
    run(t, method, popular, source);
    window.scrollTo({ top: 0 });
  };

  /** Typing in the results / corpus search bar: search once the user pauses (no Enter needed). The text box
      itself isn't trimmed while typing; history is replaced, not pushed, so Back doesn't step through keystrokes. */
  const type = (v: string) => {
    setInput(v);
    window.clearTimeout(typing.current);
    typing.current = window.setTimeout(() => {
      const t = v.trim();
      const now = current.current;
      if (t ? t === now.query : now.browsing) return; // nothing new to show
      if (!t) return browse(true);
      setQuery(t);
      setBrowsing(false);
      writeUrl(t, method, popular, true);
      run(t, method, popular, source);
    }, TYPE_DELAY);
  };

    const setMethod = (m: Method) => {
    setMethodState(m);
    if (!query) return;
    writeUrl(query, m, popular, true);
    run(query, m, popular, source);
  };

  const setPopular = (on: boolean) => {
    setPopularState(on);
    if (!query) return;
    writeUrl(query, method, on, true);
    run(query, method, on, source);
  };

  const setSource = (src: DataSource) => {
    setSourceState(src);
    try {
      localStorage.setItem(SOURCE_KEY, src);
    } catch {}
    if (query) {
      setRes(null);
      run(query, method, popular, src);
    }
  };

  const reset = () => {
    window.clearTimeout(typing.current);
    request.current++;
    setInput("");
    setQuery("");
    setBrowsing(false);
    setRes(null);
    setError(null);
    setLoading(false);
    writeUrl("", method, popular, false);
  };

  return { ready, input, setInput, type, query, browsing, browse: () => browse(), method, setMethod, popular, setPopular, source, setSource, res, error, loading, submit: (q: string) => submit(q), reset };
}

export type SearchState = ReturnType<typeof useSearch>;
