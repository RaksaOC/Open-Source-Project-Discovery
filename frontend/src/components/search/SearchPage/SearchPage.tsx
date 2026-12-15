"use client";

import { AnimatePresence, MotionConfig } from "motion/react";
import { useEffect, useState } from "react";
import { SiteHeader } from "@/components/ui/SiteHeader";
import { EASE } from "@/lib/motion";
import { servicesFor } from "@/services";
import { useMediaQuery } from "@/hooks/useMediaQuery";
import { useSearch } from "@/hooks/useSearch";
import { Browse } from "../Browse";
import { Landing } from "../Landing";
import { RepoDrawer } from "../RepoDrawer";
import { Results } from "../Results";
import { SearchBar } from "../SearchBar";
import styles from "./SearchPage.module.css";

/** The search page: the start screen, the whole corpus (empty search, ?all) or the results for a query. */
export function SearchPage() {
  const search = useSearch();
  const [openName, setOpenName] = useState<string | null>(null);
  const wide = useMediaQuery("(min-width: 761px)"); // phones keep the box in its own bar under the top bar

  useEffect(() => setOpenName(null), [search.query, search.source]);

  if (!search.ready) return <div className={styles.shell} />;

  const active = Boolean(search.query || search.browsing);
  const docked = active && wide; // after a search, wide screens move the box into the top bar

  const repo = openName ? (search.res?.results.find((r) => r.full_name === openName) ?? servicesFor(search.source).search.repo(openName)) : undefined;

  return (
    <MotionConfig reducedMotion="user" transition={{ duration: 0.4, ease: EASE }}>
      <div className={styles.shell}>
        <SiteHeader onBrand={search.reset} sticky={docked} center={docked ? <SearchBar search={search} docked /> : undefined} />
        {active && !docked && <SearchBar search={search} />}
        {search.query ? (
          <Results key={search.source} search={search} onOpenRepo={setOpenName} />
        ) : search.browsing ? (
          <Browse key={search.source} search={search} />
        ) : (
          <Landing input={search.input} onInput={search.setInput} onSubmit={search.submit} />
        )}
        <AnimatePresence>{repo && search.res && <RepoDrawer key="drawer" repo={repo} view={search.res} source={search.source} onClose={() => setOpenName(null)} onOpen={setOpenName} />}</AnimatePresence>
      </div>
    </MotionConfig>
  );
}
