"use client";

import { AnimatePresence, motion } from "motion/react";
import { useEffect, useMemo, useState } from "react";
import { cx } from "@/lib/cx";
import { EASE } from "@/lib/motion";
import { useResultFilters } from "@/lib/search/filters";
import { useMethods } from "@/hooks/useMethods";
import type { SearchState } from "@/hooks/useSearch";
import ui from "@/components/ui/primitives/primitives.module.css";
import { FilterButton } from "../FilterButton";
import { FilterSheet } from "../FilterSheet";
import { FilterSidebar } from "../FilterSidebar";
import { MethodTabs } from "../MethodTabs";
import { ResultCard } from "../ResultCard";
import { EmptyState, ErrorState } from "../ResultStates";
import { SearchProgress } from "../SearchProgress";
import styles from "./Results.module.css";

/** Results for the current query. Not remounted per query (the search bar above keeps focus while typing),
    so the filters reset here when the query changes. */
export function Results({ search, onOpenRepo }: { search: SearchState; onOpenRepo: (name: string) => void }) {
  const { res, error, loading, method } = search;
  const f = { ...useResultFilters(res?.results ?? []), popular: search.popular, setPopular: search.setPopular };
  const [sheet, setSheet] = useState(false);
  const stems = useMemo(() => new Set(res?.highlight ?? []), [res]);
  const methods = useMethods(search.source);
  const { clear } = f;
  useEffect(() => clear(), [search.query]); // eslint-disable-line react-hooks/exhaustive-deps -- reset on a new query only

  return (
    <main className={styles.page}>
      <div className={styles.content}>
        <FilterSidebar f={f} busy={!res} />
        <section className={styles.main}>
          {/* centred over the result cards, level with the sidebar's heading */}
          <div className={styles.methods}>
            <MethodTabs value={method} onChange={search.setMethod} status={methods} />
          </div>

          <div className={styles.summary}>
            <p className={styles.count} aria-live="polite">
              {res ? (
                <>
                  <b>{f.shown.length}</b> {f.shown.length === 1 ? "repository" : "repositories"}
                  {f.active > 0 && ` of ${res.results.length}`} <span className={ui.muted}>· {(res.tookMs / 1000).toFixed(3)} s{res.popular && " · popularity on"}</span>
                </>
              ) : error ? null : (
                <span className={ui.muted}>Searching…</span>
              )}
            </p>
            {res && res.results.length > 0 && <FilterButton count={f.active + (f.sort !== "best" ? 1 : 0)} onClick={() => setSheet(true)} />}
          </div>

          {error ? (
            <ErrorState error={error} onPreview={() => search.setSource("preview")} onRetry={() => search.submit(search.query)} onBm25={method !== "bm25" ? () => search.setMethod("bm25") : undefined} />
          ) : !res ? (
            <SearchProgress method={method} source={search.source} />
          ) : f.shown.length ? (
            <ol className={cx(styles.list, loading && styles.stale)}>
              <AnimatePresence initial={false} mode="popLayout">
                {f.shown.map((r, i) => (
                  <motion.li
                    key={r.full_name}
                    layout
                    initial={{ opacity: 0, y: 22, scale: 0.985 }}
                    animate={{
                      opacity: 1,
                      y: 0,
                      scale: 1,
                      transition: {
                        duration: 0.45,
                        ease: EASE,
                        delay: Math.min(i, 8) * 0.07,
                      },
                    }}
                    exit={{ opacity: 0, transition: { duration: 0.15 } }}
                  >
                    <ResultCard
                      r={r}
                      rank={i + 1}
                      method={res.method}
                      stems={stems}
                      wantTech={res.parsed?.technologies ?? []}
                      wantLevel={res.parsed?.complexity ?? null}
                      onOpen={() => onOpenRepo(r.full_name)}
                    />
                  </motion.li>
                ))}
              </AnimatePresence>
            </ol>
          ) : (
            <EmptyState hasFilters={f.active > 0} onClear={f.clear} />
          )}
        </section>
      </div>

      <FilterSheet open={sheet} onClose={() => setSheet(false)} f={f} shown={f.shown.length} />
    </main>
  );
}
