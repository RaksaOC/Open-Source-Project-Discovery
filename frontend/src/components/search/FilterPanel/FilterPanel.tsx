"use client";

import type { ReactNode } from "react";
import { Segmented } from "@/components/ui/Segmented";
import { Select } from "@/components/ui/Select";
import { ToggleChip } from "@/components/ui/ToggleChip";
import ui from "@/components/ui/primitives/primitives.module.css";
import { capitalize } from "@/lib/format";
import { LEVELS, STAR_OPTIONS, type FilterModel } from "@/lib/search/filters";
import { techLabel } from "@/domain/search";
import styles from "./FilterPanel.module.css";

/** The sort and filter controls. Shown in the sidebar on desktop and in the bottom sheet on small screens. */
export function FilterPanel({ f }: { f: FilterModel }) {
  const { filters, facets } = f;
  const levelCount = (l: string) => facets.levels.find(([k]) => k === l)?.[1] ?? 0;
  return (
    <>
      <Section title="Sort by">
        <Select value={f.sort} options={f.sortOptions} onChange={f.setSort} label="Sort results" className={styles.sort} />
        {f.setPopular && (
          <>
            <ToggleChip label="Boost popular" on={!!f.popular} onToggle={() => f.setPopular!(!f.popular)} />
            <p className={styles.hint}>Mixes in stars, forks and PageRank: 20% of the score.</p>
          </>
        )}
      </Section>
      <Section title="Stars">
        <Segmented label="Minimum stars" value={String(filters.minStars)} options={STAR_OPTIONS} onChange={(v) => f.setFilters((x) => ({ ...x, minStars: +v }))} />
      </Section>
      {/* Level only once the corpus has levels (none are estimated yet), so it never shows as an empty filter */}
      {(facets.levels.length > 0 || filters.levels.length > 0) && (
        <Section title="Level">
          {LEVELS.map((l) => (
            <ToggleChip key={l} label={capitalize(l)} count={levelCount(l)} on={filters.levels.includes(l)} disabled={!levelCount(l) && !filters.levels.includes(l)} onToggle={() => f.toggle("levels", l)} />
          ))}
        </Section>
      )}
      {facets.techs.length > 0 && (
        <Section title="Technologies">
          {facets.techs.map(([t, n]) => (
            <ToggleChip key={t} label={techLabel(t)} count={n} on={filters.techs.includes(t)} onToggle={() => f.toggle("techs", t)} />
          ))}
        </Section>
      )}
      {facets.langs.length > 0 && (
        <Section title="Language">
          {facets.langs.map(([t, n]) => (
            <ToggleChip key={t} label={t} count={n} on={filters.langs.includes(t)} onToggle={() => f.toggle("langs", t)} />
          ))}
        </Section>
      )}
    </>
  );
}

function Section({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section className={styles.section}>
      <h3 className={ui.label}>{title}</h3>
      <div className={styles.options}>{children}</div>
    </section>
  );
}
