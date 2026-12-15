"use client";

import { useState } from "react";
import { githubSearchUrl, type Slice, type SliceStatus } from "@/domain/admin";
import { ago, int } from "@/lib/format";
import { cx } from "@/lib/cx";
import { styles as s } from "../ui";
import m from "./corpus.module.css";
import { SliceRepos } from "./SliceRepos";

type Props = {
  slice: Slice;
  busy: string | null;
  onSave: (patch: { quota?: number; minStars?: number; status?: SliceStatus }) => void;
  onDiscover: () => void;
};

/** One slice (shown in a side sheet): its numbers (On GitHub opens the same search on github.com), its quota and
    star limit, and the repositories it keeps; discovery and pause are the sheet's bottom actions. */
export function SliceEditor({ slice, busy, onSave, onDiscover }: Props) {
  const [quota, setQuota] = useState(String(slice.quota));
  const [stars, setStars] = useState(String(slice.minStars));
  const dirty = Number(quota) !== slice.quota || Number(stars) !== slice.minStars;
  const paused = slice.status === "paused";

  return (
    <div className={m.sheetForm}>
      <dl className={s.kv}>
        <div>
          <dt>Kept</dt>
          <dd>{slice.kept}</dd>
        </div>
        <div>
          <dt>On GitHub</dt>
          <dd>
            <a className={m.ghLink} href={githubSearchUrl(slice.searchQuery)} target="_blank" rel="noreferrer" title={`Search GitHub: ${slice.searchQuery}`}>
              {slice.githubTotal === null ? "not searched" : int(slice.githubTotal)}
              <span aria-hidden="true"> ↗</span>
            </a>
          </dd>
        </div>
        <div>
          <dt>Quota</dt>
          <dd>{slice.quota}</dd>
        </div>
        <div>
          <dt>Discovered</dt>
          <dd>{ago(slice.lastDiscoveredAt)}</dd>
        </div>
      </dl>
      <form
        className={s.form}
        onSubmit={(e) => {
          e.preventDefault();
          onSave({ quota: Number(quota), minStars: Number(stars) });
        }}
      >
        <div className={s.row2}>
          <label className={s.field}>
            <span className={s.label}>Quota</span>
            <input className={s.input} type="number" min={1} max={1000} value={quota} onChange={(e) => setQuota(e.target.value)} />
          </label>
          <label className={s.field}>
            <span className={s.label}>Min stars</span>
            <input className={s.input} type="number" min={0} value={stars} onChange={(e) => setStars(e.target.value)} />
          </label>
        </div>
        {dirty && (
          <button className={cx(s.btn, s.primary)} disabled={busy !== null}>
            Save
          </button>
        )}
      </form>
      <SliceRepos sliceId={slice.id} />
      <div className={cx(m.formFoot, m.footActions)}>
        <button type="button" className={cx(s.btn, s.accent, m.wide)} disabled={busy !== null || paused || dirty} onClick={onDiscover} title={dirty ? "Save first" : undefined}>
          {busy === "discover" ? "Queuing…" : "Run discovery"}
        </button>
        <button type="button" className={cx(s.btn, m.wide)} disabled={busy !== null} onClick={() => onSave({ status: paused ? "active" : "paused" })}>
          {paused ? "Resume" : "Pause"}
        </button>
      </div>
    </div>
  );
}
