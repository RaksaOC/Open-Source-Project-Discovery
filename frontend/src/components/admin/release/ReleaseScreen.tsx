"use client";

import { Fragment, useState } from "react";
import { pendingTotal, versionAction, type ReleaseSummary, type Version } from "@/domain/admin";
import { useAction } from "@/hooks/admin/useAction";
import { useResource } from "@/hooks/admin/useResource";
import { ago, bytes, int } from "@/lib/format";
import { cx } from "@/lib/cx";
import { adminServices } from "@/services";
import { Empty, LoadState, Notice, Panel, Pill, ScreenHead, SkeletonTable, SkeletonTiles, Tile, firstLoad, styles as s } from "../ui";

const api = adminServices.release;
const VERSION_COLS = ["Version", "Status", "Repos", "Methods", "Built", "Checks", ""];
const SNAPSHOT_COLS = ["Snapshot", "Repos", "Slices", "Index", "Created", "Note", "Size", ""];

/** Release: build an index version beside the live one, check it, publish it (or roll back); freeze snapshots. */
export function ReleaseScreen() {
  const release = useResource(() => api.summary(), "release", 4_000);
  const action = useAction();
  const [semantic, setSemantic] = useState(true);
  const r = release.data;
  const building = r?.versions.some((v) => v.status === "queued" || v.status === "building") ?? false;

  return (
    <div className={s.screen}>
      <ScreenHead title="Release">
        <label className={s.check}>
          <input type="checkbox" checked={semantic} onChange={(e) => setSemantic(e.target.checked)} />
          Semantic and hybrid (slower)
        </label>
        <button type="button" className={cx(s.btn, s.accent)} disabled={!r || building || action.busy !== null}
          onClick={() => action.run("build", () => api.build(semantic), (id) => `Build queued (run #${id}). The worker builds it beside the live version.`, release.reload)}>
          {building ? "Building…" : "Build new version"}
        </button>
      </ScreenHead>
      <LoadState resource={release} what="releases" />
      <Notice notice={action.notice} onClose={action.clear} />
      {firstLoad(release) && (
        <>
          <SkeletonTiles labels={["Live version", "Not yet in search", "Versions", "Snapshots"]} />
          <Panel title="Index versions">
            <SkeletonTable cols={VERSION_COLS} rows={3} />
          </Panel>
          <Panel title="Snapshots">
            <SkeletonTable cols={SNAPSHOT_COLS} rows={3} />
          </Panel>
        </>
      )}
      {r && (
        <>
          <Overview r={r} />
          <Versions
            versions={r.versions}
            busy={action.busy}
            onPublish={(v) =>
              action.run(`p:${v.name}`, () => api.publish(v.name), (x) => `${x.name} is live. Search switches over as soon as it has loaded.`, release.reload)
            }
          />
          <Snapshots r={r} busy={action.busy === "snap"} onCreate={(note, idx) => action.run("snap", () => api.snapshot(note, idx), (x) => `${x.id} saved: ${int(x.repoCount)} repositories.`, release.reload)} />
        </>
      )}
    </div>
  );
}

function Overview({ r }: { r: ReleaseSummary }) {
  const n = pendingTotal(r.pending);
  return (
    <div className={s.tiles}>
      <Tile label="Live version" value={r.active ?? "none"} />
      <Tile label="Not yet in search" value={int(n)} warn={n > 0} />
      <Tile label="Versions" value={r.versions.length} />
      <Tile label="Snapshots" value={r.snapshots.length} />
    </div>
  );
}

function Versions({ versions, busy, onPublish }: { versions: Version[]; busy: string | null; onPublish: (v: Version) => void }) {
  const [open, setOpen] = useState<string | null>(null);
  return (
    <Panel title="Index versions">
      <div className={s.tableWrap} hidden={!versions.length}>
        <table className={s.table}>
          <thead>
            <tr>
              <th>Version</th>
              <th>Status</th>
              <th className={s.num}>Repos</th>
              <th>Methods</th>
              <th>Built</th>
              <th>Checks</th>
              <th />
            </tr>
          </thead>
          <tbody>
            {versions.map((v) => {
              const act = versionAction(v);
              return (
                <Fragment key={v.name}>
                  <tr>
                    <td>
                      <b>{v.name}</b>
                    </td>
                    <td>
                      <Pill status={v.status} label={v.status === "active" ? "live" : act === "rollback" ? "previous" : v.status} />
                    </td>
                    <td className={s.num}>{v.corpusCount === null ? "–" : int(v.corpusCount)}</td>
                    <td className={s.cap}>{v.methods.join(", ") || "–"}</td>
                    <td className={s.cap}>
                      {v.builtAt ? ago(v.builtAt) : "–"}
                      {v.buildSeconds ? ` · ${Math.round(v.buildSeconds)} s` : ""}
                    </td>
                    <td>
                      <Checks v={v} open={open === v.name} onToggle={() => setOpen(open === v.name ? null : v.name)} />
                    </td>
                    <td>
                      <div className={s.rowActions}>
                        {act && (
                          <button type="button" className={cx(s.btn, s.sm, act === "publish" && s.accent)} disabled={busy !== null} onClick={() => onPublish(v)}>
                            {act === "publish" ? "Publish" : "Roll back"}
                          </button>
                        )}
                      </div>
                    </td>
                  </tr>
                  {open === v.name && (
                    <tr>
                      <td colSpan={7}>
                        <ul className={s.cap} style={{ margin: 0, paddingLeft: 18, display: "grid", gap: 3 }}>
                          {v.checks.map((c) => (
                            <li key={c.name} style={{ color: c.ok ? undefined : "var(--bad)" }}>
                              {c.ok ? "Passed" : "Failed"}: {c.name}
                              {c.detail ? ` (${c.detail})` : ""}
                            </li>
                          ))}
                          {v.agreement && (
                            <li>
                              Top 10 shared with {v.agreement.with} (BM25, smoke queries): {v.agreement.top10 === null ? "n/a" : `${Math.round(v.agreement.top10 * 100)}%`}
                            </li>
                          )}
                          {v.error && <li style={{ color: "var(--bad)" }}>{v.error}</li>}
                        </ul>
                      </td>
                    </tr>
                  )}
                </Fragment>
              );
            })}
          </tbody>
        </table>
      </div>
      {!versions.length && <Empty title="No versions yet." text="Build one to publish it." />}
    </Panel>
  );
}

function Checks({ v, open, onToggle }: { v: Version; open: boolean; onToggle: () => void }) {
  if (v.status === "queued" || v.status === "building") return <span className={s.cap}>after the build</span>;
  if (v.note && !v.checks.length) return <span className={s.cap}>{v.note}</span>;
  const failed = v.checks.filter((c) => !c.ok).length;
  return (
    <button type="button" className={s.link} onClick={onToggle} aria-expanded={open}>
      {v.passed ? `${v.checks.length} passed` : failed ? `${failed} failed` : v.error ? "build failed" : "–"}
    </button>
  );
}

function Snapshots({ r, busy, onCreate }: { r: ReleaseSummary; busy: boolean; onCreate: (note: string, includeIndexes: boolean) => void }) {
  const [note, setNote] = useState("");
  const [idx, setIdx] = useState(false);
  return (
    <Panel title="Snapshots">
      <form
        className={s.toolbar}
        onSubmit={(e) => {
          e.preventDefault();
          onCreate(note, idx);
          setNote("");
        }}
      >
        <input className={s.input} value={note} onChange={(e) => setNote(e.target.value)} placeholder="Note, e.g. after the recipe slices" maxLength={300} aria-label="Snapshot note" />
        <label className={s.check}>
          <input type="checkbox" checked={idx} onChange={(e) => setIdx(e.target.checked)} />
          Include the live index
        </label>
        <button className={cx(s.btn, s.primary)} disabled={busy}>
          {busy ? "Saving…" : "Create snapshot"}
        </button>
      </form>
      <div className={s.tableWrap} hidden={!r.snapshots.length}>
        <table className={s.table}>
          <thead>
            <tr>
              <th>Snapshot</th>
              <th className={s.num}>Repos</th>
              <th className={s.num}>Slices</th>
              <th>Index</th>
              <th>Created</th>
              <th>Note</th>
              <th className={s.num}>Size</th>
              <th />
            </tr>
          </thead>
          <tbody>
            {r.snapshots.map((x) => (
              <tr key={x.id}>
                <td>
                  <b>{x.id}</b>
                </td>
                <td className={s.num}>{int(x.repoCount)}</td>
                <td className={s.num}>{x.sliceCount}</td>
                <td className={s.cap}>{x.indexVersion ?? "–"}</td>
                <td className={s.cap}>{ago(x.createdAt)}</td>
                <td>{x.note || <span className={s.cap}>–</span>}</td>
                <td className={cx(s.num, s.cap)}>{bytes(x.size)}</td>
                <td>
                  <div className={s.rowActions}>
                    <a className={cx(s.btn, s.sm)} href={x.downloadUrl} download>
                      Download
                    </a>
                  </div>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {!r.snapshots.length && <Empty title="No snapshots yet." />}
    </Panel>
  );
}
