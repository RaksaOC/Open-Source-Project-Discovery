"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import type { BrowseSort, BrowseView, DataSource, ResultView } from "@/domain/search";
import { activeCount, BROWSE_SORT_OPTIONS, NO_FILTERS, toggleIn, type FilterKey, type FilterModel, type Filters } from "@/lib/search/filters";
import { servicesFor } from "@/services";
import { toSearchError, type SearchError } from "./useSearch";

const PAGE = 24;

/**
 * The whole corpus when the search box is empty: filters run on the server (8k repos), sorted by stars or by
 * the link graph, loaded a page at a time. Changing a filter or the order starts again from the first page.
 */
export function useBrowse(source: DataSource) {
  const [filters, setFilters] = useState<Filters>(NO_FILTERS);
  const [sort, setSort] = useState<BrowseSort>("stars");
  const [view, setView] = useState<BrowseView | null>(null);
  const [items, setItems] = useState<ResultView[]>([]);
  const [error, setError] = useState<SearchError | null>(null);
  const [loading, setLoading] = useState(false);
  const [firstPage, setFirstPage] = useState(true); // a filter change, not "load more"
  const request = useRef(0);

  const load = useCallback(
    async (offset: number) => {
      const id = ++request.current;
      setLoading(true);
      setFirstPage(offset === 0);
      setError(null);
      try {
        const v = await servicesFor(source).browse.browse({ techs: filters.techs, langs: filters.langs, minStars: filters.minStars, sort, offset, limit: PAGE });
        if (id !== request.current) return;
        setView(v);
        setItems((prev) => (offset === 0 ? v.items : [...prev, ...v.items]));
      } catch (e) {
        if (id === request.current) setError(toSearchError(e));
      } finally {
        if (id === request.current) setLoading(false);
      }
    },
    [source, filters, sort],
  );

  useEffect(() => {
    load(0);
  }, [load]);

  const hasMore = !!view && items.length < view.total;
  const loadMore = () => {
    if (hasMore && !loading) load(items.length);
  };

  const model: FilterModel = useMemo(
    () => ({
      filters,
      setFilters,
      toggle: (key: FilterKey, value: string) => setFilters((f) => toggleIn(f, key, value)),
      facets: { levels: [], techs: view?.facets.techs ?? [], langs: view?.facets.langs ?? [] },
      active: activeCount(filters),
      clear: () => {
        setFilters(NO_FILTERS);
        setSort("stars");
      },
      sort,
      setSort: (s) => setSort(s as BrowseSort),
      sortOptions: BROWSE_SORT_OPTIONS,
    }),
    [filters, sort, view],
  );

  return { model, items, total: view?.total ?? null, loading, refreshing: loading && firstPage, error, hasMore, loadMore, retry: () => load(0) };
}
