"use client";

import { AnimatePresence, motion } from "motion/react";
import { useRef } from "react";
import { cx } from "@/lib/cx";
import { BOX_LAYOUT } from "@/lib/motion";
import type { SearchState } from "@/hooks/useSearch";
import { useStuck } from "@/hooks/useStuck";
import { SearchBox } from "../SearchBox";
import styles from "./SearchBar.module.css";

/** The search box above the results and the corpus. One instance for both, so the box keeps focus while typing
    switches between them; typing searches after a short pause (no Enter needed). On wide screens it is `docked` in the
    top bar, left of the theme switch; on phones it is a sticky bar of its own under the top bar. */
export function SearchBar({ search, docked = false }: { search: SearchState; docked?: boolean }) {
  const bar = useRef<HTMLDivElement>(null);
  const stuck = useStuck(bar); // frosted only once content passes behind the bar
  return (
    <div ref={bar} className={docked ? styles.docked : cx(styles.bar, stuck && styles.stuck)}>
      <motion.div className={styles.box} layoutId="search-box" transition={BOX_LAYOUT}>
        <SearchBox value={search.input} onChange={search.type} onSubmit={search.submit} onClear={search.browse} />
      </motion.div>
      <AnimatePresence>
        {search.loading && (
          <motion.span
            key="progress"
            className={styles.progress}
            initial={{ scaleX: 0 }}
            animate={{ scaleX: 0.85, transition: { duration: 1.1, ease: [0.1, 0.7, 0.3, 1] } }}
            exit={{ scaleX: 1, opacity: 0, transition: { scaleX: { duration: 0.2 }, opacity: { duration: 0.3, delay: 0.15 } } }}
          />
        )}
      </AnimatePresence>
    </div>
  );
}
