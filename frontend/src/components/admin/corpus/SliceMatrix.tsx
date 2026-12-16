"use client";

import { Fragment } from "react";
import { cx } from "@/lib/cx";
import { otherSlices, sliceMatrix, type CorpusSummary } from "@/domain/admin";
import { Skel, styles as s } from "../ui";
import m from "./corpus.module.css";

type Props = { corpus: CorpusSummary; selected: number | null; onSelect: (id: number) => void };

/** The domain × framework grid, shaded by repositories kept. Thin cells are outlined, paused ones hatched. */
export function SliceMatrix({ corpus, selected, onSelect }: Props) {
  const rows = sliceMatrix(corpus);
  const max = Math.max(1, ...corpus.slices.filter((x) => !x.other).map((x) => x.kept));
  return (
    <div className={m.gridWrap}>
      <div className={m.grid} style={{ gridTemplateColumns: `150px repeat(${corpus.frameworks.length}, minmax(40px, 1fr))` }}>
        <span />
        {corpus.frameworks.map((f) => (
          <span key={f} className={m.colHead} title={f}>
            {f}
          </span>
        ))}
        {rows.map((r) => (
          <Row key={r.domain} domain={r.domain} cells={r.cells} max={max} selected={selected} onSelect={onSelect} />
        ))}
      </div>
      <p className={s.cap}>
        <span className={cx(m.key, m.keyThin)} /> under 20 kept <span className={cx(m.key, m.keyPaused)} /> paused
      </p>
    </div>
  );
}

function Row({ domain, cells, max, selected, onSelect }: { domain: string; cells: ReturnType<typeof sliceMatrix>[number]["cells"]; max: number; selected: number | null; onSelect: (id: number) => void }) {
  return (
    <>
      <span className={m.rowHead} title={domain}>
        {domain}
      </span>
      {cells.map((c, i) =>
        c ? (
          <button
            key={c.id}
            type="button"
            className={cx(m.cell, c.thin && c.status === "active" && m.thin, c.status === "paused" && m.paused, c.id === selected && m.on)}
            style={{ background: `color-mix(in srgb, var(--accent) ${Math.round((c.kept / max) * 70)}%, var(--bg))` }}
            title={`${c.name}: ${c.kept} kept of quota ${c.quota}${c.status === "paused" ? " (paused)" : ""}`}
            onClick={() => onSelect(c.id)}
          >
            {c.kept}
          </button>
        ) : (
          <span key={i} className={m.none} />
        ),
      )}
    </>
  );
}

/** Slices of unrelated topics (the "other" share): kept outside the grid. */
export function OtherSlices({ corpus, selected, onSelect }: Props) {
  const list = otherSlices(corpus);
  if (!list.length) return null;
  return (
    <div className={s.form}>
      <span className={s.label}>Other topics</span>
      <div className={s.chips}>
        {list.map((x) => (
          <button key={x.id} type="button" className={cx(s.chip, x.id === selected && s.chipOn, x.thin && s.chipThin)} onClick={() => onSelect(x.id)}>
            {x.framework} <b>{x.kept}</b>
            {x.status === "paused" && <span className={s.cap}>paused</span>}
          </button>
        ))}
      </div>
    </div>
  );
}

/** The slice grid while the corpus loads: row heads and rows of shimmering cells. */
export function SliceMatrixSkeleton({ rows = 12, cols = 12 }: { rows?: number; cols?: number }) {
  return (
    <div className={m.gridWrap} role="status" aria-label="Loading the slices">
      <div className={m.grid} style={{ gridTemplateColumns: `150px repeat(${cols}, minmax(40px, 1fr))` }}>
        <span />
        {Array.from({ length: cols }, (_, i) => (
          <span key={i} className={m.colHead}>
            <Skel w={10} h={44 + ((i * 7) % 20)} />
          </span>
        ))}
        {Array.from({ length: rows }, (_, r) => (
          <Fragment key={r}>
            <span className={m.rowHead}>
              <Skel w={`${55 + ((r * 13) % 35)}%`} />
            </span>
            {Array.from({ length: cols }, (_, i) => (
              <Skel key={i} h={30} className={m.skelCell} />
            ))}
          </Fragment>
        ))}
      </div>
    </div>
  );
}
