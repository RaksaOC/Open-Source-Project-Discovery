"use client";

import { AnimatePresence, motion } from "motion/react";
import { useEffect, useRef, useState } from "react";
import { cx } from "@/lib/cx";
import { EASE } from "@/lib/motion";
import { useBrowse } from "@/hooks/useBrowse";
import type { SearchState } from "@/hooks/useSearch";
import { servicesFor } from "@/services";
import ui from "@/components/ui/primitives/primitives.module.css";
import { FilterButton } from "../FilterButton";
import { FilterSheet } from "../FilterSheet";
import { FilterSidebar } from "../FilterSidebar";
import { RepoDrawer } from "../RepoDrawer";
import { ResultCard } from "../ResultCard";
import { EmptyState, ErrorState } from "../ResultStates";
import layout from "../Results/Results.module.css";
import styles from "./Browse.module.css";

/** The whole corpus, when the search box is empty: no query, so no method tabs or scores; filters, and sorting by stars or links. */
export function Browse({ search }: { search: SearchState }) {
  const b = useBrowse(search.source);
  const [sheet, setSheet] = useState(false);
  const [open, setOpen] = useState<string | null>(null);
  const more = useRef<HTMLDivElement>(null);
  const repo = open ? (b.items.find((r) => r.full_name === open) ?? servicesFor(search.source).search.repo(open)) : undefined;

  // load the next page when the end of the list scrolls into view
  const { hasMore, loadMore } = b;
  useEffect(() => {
    const el = more.current;
    if (!el || !hasMore) return;
    const io = new IntersectionObserver((e) => e[0].isIntersecting && loadMore(), { rootMargin: "600px" });
    io.observe(el);
    return () => io.disconnect();
  }, [hasMore, loadMore]);

  return (
    <main className={layout.page}>
      <div className={layout.content}>
        <FilterSidebar f={b.model} busy={b.total === null} />
        <section className={layout.main}>
          <div className={styles.mobileBar}>
            <FilterButton count={b.model.active + (b.model.sort !== "stars" ? 1 : 0)} onClick={() => setSheet(true)} />
          </div>

          {b.error ? (
            <ErrorState error={b.error} onPreview={() => search.setSource("preview")} onRetry={b.retry} />
          ) : b.total === null ? (
            <p className={cx(ui.muted, styles.wait)}>Loading the corpus…</p>
          ) : b.items.length ? (
            <>
              <ol className={cx(layout.list, b.refreshing && layout.stale)}>
                <AnimatePresence initial={false}>
                  {b.items.map((r, i) => (
                    <motion.li
                      key={r.full_name}
                      initial={{ opacity: 0, y: 18 }}
                      animate={{ opacity: 1, y: 0, transition: { duration: 0.4, ease: EASE, delay: Math.min(i % 24, 8) * 0.05 } }}
                    >
                      <ResultCard r={r} onOpen={() => setOpen(r.full_name)} />
                    </motion.li>
                  ))}
                </AnimatePresence>
              </ol>
              <div ref={more} className={styles.more}>
                {b.hasMore && (
                  <button className={cx(ui.btn, ui.ghost)} onClick={b.loadMore} disabled={b.loading}>
                    {b.loading && !b.refreshing ? "Loading…" : "Load more"}
                  </button>
                )}
              </div>
            </>
          ) : (
            <EmptyState hasFilters={b.model.active > 0} onClear={b.model.clear} />
          )}
        </section>
      </div>

      <FilterSheet open={sheet} onClose={() => setSheet(false)} f={b.model} shown={b.total ?? 0} />
      <AnimatePresence>{repo && <RepoDrawer key="drawer" repo={repo} source={search.source} onClose={() => setOpen(null)} onOpen={setOpen} />}</AnimatePresence>
    </main>
  );
}
