"use client";

import { useState } from "react";
import { matchSlices, otherSlices, OTHER, type CorpusSummary } from "@/domain/admin";
import { Select, type SelectOption } from "@/components/ui/Select";
import { ago } from "@/lib/format";
import { cx } from "@/lib/cx";
import { styles as s } from "../ui";
import m from "./corpus.module.css";

/** Discover (or rediscover) a slice, a whole domain or framework, or everything: pick a domain and a framework,
    "All" for either. Paused slices are listed but skipped. */
export function DiscoverForm({ corpus, busy, onDiscover }: { corpus: CorpusSummary; busy: boolean; onDiscover: (ids: number[]) => void }) {
  const [domain, setDomain] = useState("");
  const [framework, setFramework] = useState("");
  const isOther = domain === OTHER;
  const seconds = isOther ? otherSlices(corpus).map((x) => x.framework) : corpus.frameworks;
  const matches = matchSlices(corpus, domain, framework);
  const active = matches.filter((x) => x.status === "active");
  const opt = (value: string, label = value): SelectOption<string> => ({ value, label });
  const domainOptions = [opt("", "All"), ...corpus.domains.map((d) => opt(d)), opt(OTHER, "other topics")];
  const secondOptions = [opt("", "All"), ...seconds.map((f) => opt(f))];

  return (
    <form
      className={m.sheetForm}
      onSubmit={(e) => {
        e.preventDefault();
        onDiscover(active.map((x) => x.id));
      }}
    >
      <fieldset className={m.section}>
        <legend className={s.label}>Slices</legend>
        <div className={s.field}>
          <span className={m.fieldName}>Domain</span>
          <Select
            label="Domain"
            value={domain}
            options={domainOptions}
            onChange={(v) => {
              setDomain(v);
              setFramework("");
            }}
            className={m.selectWide}
          />
        </div>
        <div className={s.field}>
          <span className={m.fieldName}>{isOther ? "Topic" : "Framework"}</span>
          <Select label={isOther ? "Topic" : "Framework"} value={framework} options={secondOptions} onChange={setFramework} className={m.selectWide} />
        </div>
      </fieldset>

      <fieldset className={m.section}>
        <legend className={s.label}>
          Matches <span className={m.count}>{matches.length}</span>
        </legend>
        <ul className={m.axisList}>
          {matches.map((x) => (
            <li key={x.id} className={cx(m.matchRow, x.status === "paused" && m.dim)}>
              <span className={m.axisName}>{x.other || domain ? x.framework : framework ? x.domain : x.name}</span>
              <span className={s.cap}>{x.status === "paused" ? "paused" : `${x.kept} kept · ${ago(x.lastDiscoveredAt)}`}</span>
            </li>
          ))}
        </ul>
      </fieldset>

      <div className={m.formFoot}>
        <button className={cx(s.btn, s.accent, m.wide)} disabled={busy || active.length === 0}>
          {busy ? "Queuing…" : `Discover · ${active.length} ${active.length === 1 ? "slice" : "slices"}`}
        </button>
      </div>
    </form>
  );
}
