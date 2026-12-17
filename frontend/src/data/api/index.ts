/* The real backend: FastAPI (backend/app/api.py), reached through Next's /api rewrite.
   The DTO types mirror backend/app/domain.py; the mappers turn them into the frontend's domain types. */
import { isTech, METHOD_INFO, type BrowseView, type Health, type LinkView, type Method, type MethodStatus, type RelatedRepo, type ResultView, type SearchView } from "@/domain/search";
import { stemWord } from "@/lib/search/text";
import type { Services } from "@/services/ports";
import { get } from "./http";

// ---- what the API sends ---------------------------------------------------------------------
export interface LinkDto { cited_by: number; links_to: number; pagerank_rank: number | null; authority_rank: number | null; hub_rank: number | null; cited_by_top: string[] }
export interface RelatedDto { full_name: string; url: string; description: string; stars: number }
interface ResultDto {
  rank: number;
  full_name: string;
  url: string;
  description: string;
  snippet: string;
  topics: string[];
  language: string;
  technologies: string[];
  complexity: string;
  license: string;
  stars: number;
  forks: number;
  pushed_at: string;
  score: number;
  matched: string[];
  ranks: Partial<Record<"bm25" | "semantic", number | null>>;
  links: LinkDto | null;
  related: RelatedDto[];
  popularity: number | null;
}
interface SearchResponseDto { query: string; method: Method; terms: string[]; results: ResultDto[]; took_ms: number; popular: boolean }
type RepoCardDto = Omit<ResultDto, "rank" | "score" | "matched" | "ranks" | "popularity">;
interface BrowseDto { total: number; offset: number; items: RepoCardDto[]; technologies: [string, number][]; languages: [string, number][] }
interface MethodInfoDto { id: Method; title: string; description: string; available: boolean; reason: string | null; settings: Record<string, unknown> }
interface HealthDto {
  ok: boolean; index_ready: boolean; methods: Method[]; default_method: Method | null; corpus_size: number;
  built_at: string | null; errors: Record<string, string>;
}

// ---- mappers --------------------------------------------------------------------------------
const rankText = (n: number | null | undefined) => (n ? `#${n}` : "not in its top 50");

function result(r: ResultDto, top: number, method: Method): ResultView {
  const reasons = [];
  if (r.matched.length) reasons.push({ label: "Words", text: r.matched.join(", ") });
  if (method === "hybrid") reasons.push({ label: "Found by", text: `BM25 ${rankText(r.ranks.bm25)} · Semantic ${rankText(r.ranks.semantic)}` });
  if (r.popularity !== null) reasons.push({ label: "Popularity", text: `${r.popularity.toFixed(2)} of 1, from stars, forks and PageRank (20% of the score)` });
  reasons.push({ label: r.popularity !== null ? "Final score" : `${METHOD_INFO[method].label} score`, text: method === "boolean" && r.popularity === null ? "matched" : r.score.toFixed(3) });
  return { ...card(r), score: top > 0 ? Math.max(0, r.score / top) : 0, rawScore: r.score, reasons };
}

export const linkView = (l: LinkDto | null): LinkView | null =>
  l && { citedBy: l.cited_by, linksTo: l.links_to, pagerankRank: l.pagerank_rank, hubRank: l.hub_rank, citedByTop: l.cited_by_top };
export const relatedView = (x: RelatedDto): RelatedRepo => ({ ...x, complexity: "not specified" });

/** The fields every repository has, ranked or not. */
function card(r: RepoCardDto): ResultView {
  return {
    full_name: r.full_name,
    url: r.url,
    description: r.description,
    snippet: r.snippet || r.description,
    technologies: r.technologies,
    complexity: r.complexity,
    topics: r.topics,
    stars: r.stars,
    forks: r.forks,
    score: 0,
    reasons: [],
    language: r.language && r.language !== "not specified" ? r.language : undefined,
    updated: r.pushed_at ? r.pushed_at.slice(0, 10) : undefined, // the UI formats a date (YYYY-MM-DD)
    license: r.license && r.license !== "not specified" && r.license !== "NOASSERTION" ? r.license : undefined,
    methodScores: null,
    methodRanks: null,
    links: linkView(r.links),
    related: r.related.map(relatedView),
  };
}

function searchView(d: SearchResponseDto, tookMs: number): SearchView {
  const top = Math.max(0, ...d.results.map((r) => r.score));
  return {
    source: "live",
    query: d.query,
    method: d.method,
    popular: d.popular,
    // what the shared tokenizer kept: tech names apart, the rest is what the repo should do
    parsed: { functionality: d.terms.filter((t) => !isTech(t)).join(" "), technologies: d.terms.filter(isTech), complexity: null },
    results: d.results.map((r) => result(r, top, d.method)),
    excluded: [],
    highlight: [...new Set(d.terms.map(stemWord).filter((w) => w.length > 2))],
    tookMs,
  };
}

const browseView = (d: BrowseDto): BrowseView => ({
  source: "live",
  total: d.total,
  items: d.items.map(card),
  facets: { techs: d.technologies, langs: d.languages },
});

const methodStatus = (m: MethodInfoDto): MethodStatus => ({ id: m.id, available: m.available, reason: m.reason });

const health = (h: HealthDto): Health => ({
  ok: h.ok, indexReady: h.index_ready, methods: h.methods, defaultMethod: h.default_method, corpusSize: h.corpus_size,
  builtAt: h.built_at, errors: h.errors,
});

export function createApiServices(): Services {
  return {
    source: "live",
    search: {
      async search(q, method, opts) {
        const t0 = performance.now();
        const d = await get<SearchResponseDto>("/search", { q, method, k: 20, popular: opts?.popular || undefined }, opts?.signal);
        return searchView(d, Math.round(performance.now() - t0));
      },
      repo: () => undefined,
    },
    browse: {
      async browse(q, opts) {
        const params = { tech: q.techs, lang: q.langs, min_stars: q.minStars || undefined, sort: q.sort, offset: q.offset, limit: q.limit };
        return browseView(await get<BrowseDto>("/repos", params, opts?.signal));
      },
    },
    methods: { list: async () => (await get<MethodInfoDto[]>("/methods")).map(methodStatus) },
    health: { check: async () => health(await get<HealthDto>("/health")) },
  };
}
