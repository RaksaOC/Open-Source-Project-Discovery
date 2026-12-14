"use client";

import { useState } from "react";
import { AXIS_LABEL, type Axis, type NewAxis } from "@/domain/admin";
import { cx } from "@/lib/cx";
import { styles as s } from "../ui";
import m from "./corpus.module.css";

const PLACEHOLDER: Record<Axis, string> = { domain: "recipe planner", framework: "flask", topic: "weather app" };
const DEFAULTS = { name: "", minStars: "5", quota: "50", discover: true };

/** Add a domain (a grid row), a framework (a column) or an other topic: one name, how each of its slices
    samples, and the submit button pinned to the bottom of its sheet. `slices`: how many it will make. */
export function AddAxisForm({ axis, slices, busy, onAdd }: { axis: Axis; slices: number; busy: boolean; onAdd: (a: NewAxis) => Promise<boolean> }) {
  const [f, setF] = useState(DEFAULTS);
  const set = (k: keyof typeof DEFAULTS) => (e: React.ChangeEvent<HTMLInputElement>) =>
    setF({ ...f, [k]: e.target.type === "checkbox" ? e.target.checked : e.target.value });
  const label = AXIS_LABEL[axis];

  return (
    <form
      className={m.sheetForm}
      onSubmit={async (e) => {
        e.preventDefault();
        const ok = await onAdd({ axis, name: f.name, minStars: Number(f.minStars), quota: Number(f.quota), discover: f.discover });
        if (ok) setF(DEFAULTS);
      }}
    >
      <fieldset className={m.section}>
        <legend className={s.label}>{label}</legend>
        <label className={s.field}>
          <span className={m.fieldName}>Name</span>
          <input className={cx(s.input, m.tall)} value={f.name} onChange={set("name")} placeholder={PLACEHOLDER[axis]} required autoFocus />
        </label>
      </fieldset>

      <fieldset className={m.section}>
        <legend className={s.label}>Sampling</legend>
        <label className={s.field}>
          <span className={m.fieldName}>Min stars</span>
          <input className={cx(s.input, m.tall)} type="number" min={0} value={f.minStars} onChange={set("minStars")} />
        </label>
        <label className={s.field}>
          <span className={m.fieldName}>Quota per slice</span>
          <input className={cx(s.input, m.tall)} type="number" min={1} max={1000} value={f.quota} onChange={set("quota")} />
        </label>
        <label className={s.check}>
          <input type="checkbox" checked={f.discover} onChange={set("discover")} />
          Run discovery now
        </label>
      </fieldset>

      <div className={m.formFoot}>
        <button className={cx(s.btn, s.primary, m.wide)} disabled={busy || slices === 0}>
          {busy ? "Adding…" : `Add ${label} · ${slices} ${slices === 1 ? "slice" : "slices"}`}
        </button>
      </div>
    </form>
  );
}
