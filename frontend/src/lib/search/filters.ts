import { useMemo, useState, type Dispatch, type SetStateAction } from "react";
import type { BrowseSort, Facet, ResultView } from "@/domain/search";

export type Sort = "best" | "updated" | BrowseSort;
export type FilterKey = "levels" | "techs" | "langs";

export interface Filters {
  levels: string[];
  techs: string[];
  langs: string[];
  minStars: number;
}

export const NO_FILTERS: Filters = { levels: [], techs: [], langs: [], minStars: 0 };
export const LEVELS = ["beginner", "intermediate", "advanced"] as const;

export const SORT_OPTIONS: { value: Sort; label: string }[] = [
  { value: "best", label: "Best match" },
  { value: "stars", label: "Most stars" },
  { value: "updated", label: "Recently updated" },
];

/** Browsing has no query, so no best match; the link graph gives two orders of its own. */
export const BROWSE_SORT_OPTIONS: { value: Sort; label: string }[] = [
  { value: "stars", label: "Most stars" },
  { value: "pagerank", label: "Highest PageRank" },
  { value: "hubs", label: "Best lists (HITS hubs)" },
];

export const STAR_OPTIONS = [
  { value: "0", label: "Any" },
  { value: "100", label: "100+" },
  { value: "1000", label: "1k+" },
];

/** What the filter panel works on. Search results and browsing sort by different things. */
export interface FilterModel {
  filters: Filters;
  setFilters: Dispatch<SetStateAction<Filters>>;
  toggle: (key: FilterKey, value: string) => void;
  facets: { levels: Facet; techs: Facet; langs: Facet };
  active: number;
  clear: () => void;
  sort: Sort;
  setSort: (s: Sort) => void;
  sortOptions: { value: Sort; label: string }[]; // the first one is the default
  /** Search only: mix stars, forks and PageRank into the order (runs on the server). */
  popular?: boolean;
  setPopular?: (on: boolean) => void;
}

export const toggleIn = (f: Filters, key: FilterKey, value: string): Filters => ({
  ...f,
  [key]: f[key].includes(value) ? f[key].filter((x) => x !== value) : [...f[key], value],
});

export const isSorted = (f: Pick<FilterModel, "sort" | "sortOptions">) => f.sort !== f.sortOptions[0].value;

export const activeCount = (f: Filters) => f.levels.length + f.techs.length + f.langs.length + (f.minStars ? 1 : 0);

function count(results: ResultView[], pick: (r: ResultView) => string[]): Facet {
  const m = new Map<string, number>();
  results.forEach((r) => pick(r).forEach((k) => m.set(k, (m.get(k) ?? 0) + 1)));
  return [...m.entries()].sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0]));
}

/** Filter + sort state for one result list, with the counts the filter sheet shows. */
export function useResultFilters(results: ResultView[]) {
  const [filters, setFilters] = useState<Filters>(NO_FILTERS);
  const [sort, setSort] = useState<Sort>("best");

  const shown = useMemo(() => {
    const out = results.filter(
      (r) =>
        (!filters.levels.length || filters.levels.includes(r.complexity)) &&
        (!filters.techs.length || filters.techs.every((t) => r.technologies.includes(t))) &&
        (!filters.langs.length || (r.language && filters.langs.includes(r.language))) &&
        r.stars >= filters.minStars,
    );
    if (sort === "stars") out.sort((a, b) => b.stars - a.stars);
    if (sort === "updated") out.sort((a, b) => (b.updated ?? "").localeCompare(a.updated ?? ""));
    return out;
  }, [results, filters, sort]);

  const facets = useMemo(
    () => ({
      levels: count(results, (r) => (r.complexity && r.complexity !== "not specified" ? [r.complexity] : [])),
      techs: count(results, (r) => r.technologies),
      langs: count(results, (r) => (r.language ? [r.language] : [])),
    }),
    [results],
  );

  const toggle = (key: FilterKey, value: string) => setFilters((f) => toggleIn(f, key, value));
  const active = activeCount(filters);
  const clear = () => {
    setFilters(NO_FILTERS);
    setSort("best");
  };

  return { filters, setFilters, sort, setSort, sortOptions: SORT_OPTIONS, shown, facets, toggle, active, clear };
}

export type ResultFilters = ReturnType<typeof useResultFilters>;
