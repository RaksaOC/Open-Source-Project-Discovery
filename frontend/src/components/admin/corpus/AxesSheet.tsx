"use client";

import { useState } from "react";
import { AXIS_LABEL, axisItems, type Axis, type AxisItem, type CorpusSummary } from "@/domain/admin";
import { int } from "@/lib/format";
import { cx } from "@/lib/cx";
import { PencilIcon, PlusIcon, SearchIcon, TrashIcon } from "../icons";
import { styles as s } from "../ui";
import m from "./corpus.module.css";

const SECTIONS: { axis: Axis; title: string }[] = [
  { axis: "domain", title: "Domains" },
  { axis: "framework", title: "Frameworks" },
  { axis: "topic", title: "Other topics" },
];

type Props = {
  corpus: CorpusSummary;
  busy: string | null;
  onAdd: (axis: Axis) => void;
  onRename: (axis: Axis, name: string, newName: string) => Promise<boolean>;
  onDelete: (axis: Axis, name: string) => Promise<boolean>;
};

/** Every domain, framework and other topic, with its slices and repos: rename or delete each, add slices. */
export function AxesSheet({ corpus, busy, onAdd, onRename, onDelete }: Props) {
  // one row at a time is being edited or confirmed: "axis|name"
  const [editing, setEditing] = useState<string | null>(null);
  const [deleting, setDeleting] = useState<string | null>(null);
  const [query, setQuery] = useState<Record<Axis, string>>({ domain: "", framework: "", topic: "" });

  return (
    <div className={m.axes}>
      {SECTIONS.map(({ axis, title }) => {
        const all = axisItems(corpus, axis);
        const q = query[axis].trim().toLowerCase();
        const items = q ? all.filter((it) => it.name.toLowerCase().includes(q)) : all;
        return (
          <section key={axis} className={m.section}>
            <div className={m.sectionHead}>
              <span className={s.label}>
                {title} <span className={m.count}>{all.length}</span>
              </span>
              <button type="button" className={s.iconBtn} onClick={() => onAdd(axis)} aria-label={`Add ${AXIS_LABEL[axis]}`} title={`Add ${AXIS_LABEL[axis]}`}>
                <PlusIcon />
              </button>
            </div>
            {all.length > 1 && (
              <label className={m.search}>
                <SearchIcon />
                <input
                  className={s.input}
                  type="search"
                  value={query[axis]}
                  onChange={(e) => setQuery({ ...query, [axis]: e.target.value })}
                  placeholder={`Search ${title.toLowerCase()}`}
                  aria-label={`Search ${title.toLowerCase()}`}
                />
              </label>
            )}
            <ul className={m.axisList}>
              {items.map((it) => {
                const key = `${axis}|${it.name}`;
                return (
                  <Row
                    key={key}
                    item={it}
                    busy={busy !== null}
                    mode={editing === key ? "edit" : deleting === key ? "delete" : "view"}
                    onEdit={() => {
                      setDeleting(null);
                      setEditing(key);
                    }}
                    onAskDelete={() => {
                      setEditing(null);
                      setDeleting(key);
                    }}
                    onCancel={() => {
                      setEditing(null);
                      setDeleting(null);
                    }}
                    onRename={async (v) => (await onRename(axis, it.name, v)) && setEditing(null)}
                    onDelete={async () => (await onDelete(axis, it.name)) && setDeleting(null)}
                  />
                );
              })}
              {!items.length && <li className={s.cap}>{q ? "No match." : "None yet."}</li>}
            </ul>
          </section>
        );
      })}
    </div>
  );
}

type RowProps = {
  item: AxisItem;
  busy: boolean;
  mode: "view" | "edit" | "delete";
  onEdit: () => void;
  onAskDelete: () => void;
  onCancel: () => void;
  onRename: (name: string) => void;
  onDelete: () => void;
};

function Row({ item, busy, mode, onEdit, onAskDelete, onCancel, onRename, onDelete }: RowProps) {
  const [value, setValue] = useState(item.name);
  const meta = `${item.slices} ${item.slices === 1 ? "slice" : "slices"} · ${int(item.kept)} repos`;

  if (mode === "edit")
    return (
      <li className={m.axisRow}>
        <form
          className={m.axisEdit}
          onSubmit={(e) => {
            e.preventDefault();
            onRename(value);
          }}
        >
          <input className={cx(s.input, m.grow)} value={value} onChange={(e) => setValue(e.target.value)} autoFocus aria-label={`New name for ${item.name}`} />
          <button className={cx(s.btn, s.sm, s.primary)} disabled={busy || !value.trim()}>
            Save
          </button>
          <button type="button" className={cx(s.btn, s.sm)} onClick={onCancel}>
            Cancel
          </button>
        </form>
      </li>
    );

  return (
    <li className={cx(m.axisRow, mode === "delete" && m.axisDanger)}>
      <div className={m.axisMain}>
        <span className={m.axisName}>{item.name}</span>
        <span className={s.cap}>
          {meta}
          {item.thin > 0 && <span className={m.thinTag}>{item.thin} thin</span>}
        </span>
      </div>
      {mode === "view" ? (
        <div className={m.axisActions}>
          <button type="button" className={m.ghostIcon} onClick={onEdit} aria-label={`Rename ${item.name}`} title="Rename">
            <PencilIcon />
          </button>
          <button type="button" className={cx(m.ghostIcon, m.danger)} onClick={onAskDelete} aria-label={`Delete ${item.name}`} title="Delete">
            <TrashIcon />
          </button>
        </div>
      ) : (
        <div className={m.confirmRow}>
          <span className={s.cap}>
            Delete {item.slices === 1 ? "its slice" : `its ${item.slices} slices`}? Repos no other slice found leave search at the next release.
          </span>
          <div className={s.actions}>
            <button type="button" className={cx(s.btn, s.sm, m.dangerBtn)} disabled={busy} onClick={onDelete}>
              Delete
            </button>
            <button type="button" className={cx(s.btn, s.sm)} onClick={onCancel}>
              Cancel
            </button>
          </div>
        </div>
      )}
    </li>
  );
}
