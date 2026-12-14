"use client";

import { AnimatePresence, motion } from "motion/react";
import { useEffect, useState } from "react";
import type { Method } from "@/domain/search";
import { SAMPLE_REPOS } from "@/content/sampleRepos";

const SAMPLE_SIZE = SAMPLE_REPOS.length;
import { METHOD_INFO } from "@/domain/search";
import type { DataSource } from "@/domain/search";
import styles from "./SearchProgress.module.css";

/** Shown while a new search runs: one line naming the current pipeline step, above shimmering placeholder cards. */
export function SearchProgress({ method, source }: { method: Method; source: DataSource }) {
  const what = source === "preview" ? `${SAMPLE_SIZE} sample repositories` : "the index";
  const steps = ["Reading your query", `Ranking ${what} with ${METHOD_INFO[method].label}`, "Boosting popular projects", "Explaining each match"];
  const [step, setStep] = useState(0);
  useEffect(() => {
    const id = window.setInterval(() => setStep((s) => Math.min(s + 1, steps.length - 1)), 400);   // slower than the fade, so each step is readable
    return () => window.clearInterval(id);
  }, [steps.length]);

  return (
    <div role="status" aria-live="polite">
      <p className={styles.line}>
        <span className={styles.spin} aria-hidden="true" />
        <AnimatePresence mode="wait" initial={false}>
          <motion.span key={step} initial={{ opacity: 0, y: 4 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0, y: -4 }} transition={{ duration: 0.12 }}>
            {steps[step]}
          </motion.span>
        </AnimatePresence>
      </p>
      <ol className={styles.cards} aria-hidden="true">
        {[0, 1, 2].map((i) => (
          <motion.li key={i} className={styles.card} initial={{ opacity: 0, y: 12 }} animate={{ opacity: 1, y: 0 }} transition={{ delay: 0.1 + i * 0.08 }}>
            <span style={{ width: "38%", height: 16 }} />
            <span style={{ width: "82%" }} />
            <span style={{ width: "64%" }} />
            <span className={styles.chips}>
              <i />
              <i />
              <i />
            </span>
          </motion.li>
        ))}
      </ol>
    </div>
  );
}
