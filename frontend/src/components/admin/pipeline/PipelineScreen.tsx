"use client";

import { useUrlChoice, useUrlInt, writeParams } from "@/hooks/admin/useUrlParam";
import { MAX_ATTEMPTS, jobSummary, runProgress, type JobStatus, type PipelineSummary, type Run } from "@/domain/admin";
import { useAction } from "@/hooks/admin/useAction";
import { useResource } from "@/hooks/admin/useResource";
import { ago, int } from "@/lib/format";
import { cx } from "@/lib/cx";
import { adminServices } from "@/services";
import { Segmented } from "@/components/ui/Segmented/Segmented";
import { Bar, Empty, LoadState, Notice, Pager, Panel, Pill, ScreenHead, SkeletonTable, SkeletonTiles, Stale, Tile, firstLoad, styles as s } from "../ui";
import { StateView } from "@/components/ui/StateView";

const api = adminServices.pipeline;
const LIMIT = 25;
const POLL = 3_000;
type Filter = "all" | JobStatus;
const STATUSES = ["all", "pending", "running", "done", "failed", "cancelled"] as const;
const RUN_COLS = ["#", "Run", "Status", "Progress", "Started", ""];
const JOB_COLS = ["#", "Type", "Target", "Status", "Tries", "Updated", ""];
const FILTERS: { value: Filter; label: string }[] = STATUSES.map((v) => ({
  value: v as Filter,
  label: v === "all" ? "All" : v[0].toUpperCase() + v.slice(1),
}));

/** Pipeline: the worker, the runs it is working through and every job in the queue. The picked run and the jobs'
    filter and page live in the URL (?run=…&status=…&page=…). */
export function PipelineScreen() {
  const summary = useResource(() => api.summary(), "pipeline", POLL);
  const action = useAction();
  const runId = useUrlInt("run", null);
  const setRunId = (id: number | null) => writeParams({ run: id, page: null });
  const p = summary.data;

  return (
    <div className={s.screen}>
      <ScreenHead title="Pipeline" />
      <LoadState resource={summary} what="the pipeline" />
      <Notice notice={action.notice} onClose={action.clear} />
      {firstLoad(summary) && (
        <>
          <SkeletonTiles labels={["Worker", "Pending", "Running", "Done", "Failed"]} />
          <Panel title="Runs">
            <SkeletonTable cols={RUN_COLS} rows={4} />
          </Panel>
        </>
      )}
      {p && (
        <>
          <div className={s.tiles}>
            <WorkerTile p={p} />
            <Tile label="Pending" value={int(p.counts.pending ?? 0)} />
            <Tile label="Running" value={int(p.counts.running ?? 0)} />
            <Tile label="Done" value={int(p.counts.done ?? 0)} />
            <Tile label="Failed" value={int(p.counts.failed ?? 0)} warn={(p.counts.failed ?? 0) > 0} />
          </div>
          {!p.worker?.online && (
            <Panel title="Worker">
              <StateView art="offline" title="The worker is offline." text="Jobs wait in the queue until it starts. From backend/, with DATABASE_URL set:" compact>
                <div className={s.code}>python -m app.admin worker</div>
              </StateView>
            </Panel>
          )}
          <Runs
            runs={p.runs}
            runId={runId}
            onPick={(id) => setRunId(id === runId ? null : id)}
            onCancel={(id) => action.run(`run:${id}`, () => api.cancelRun(id), () => `Run #${id} cancelled. Pending jobs won't start.`, summary.reload)}
            busy={action.busy}
          />
        </>
      )}
      {/* loads on its own, beside the summary */}
      {(!summary.error || p) && <Jobs runId={runId} onClearRun={() => setRunId(null)} onChanged={summary.reload} />}
    </div>
  );
}

function WorkerTile({ p }: { p: PipelineSummary }) {
  const w = p.worker;
  const online = Boolean(w?.online);
  const quota = w?.quota ?? {};
  return (
    <div className={cx(s.tile)}>
      <span className={s.label}>Worker</span>
      <span>
        <Pill status={online ? "online" : "offline"} />
      </span>
      <span className={s.cap}>
        {!w ? "never started" : online ? (w.job ? `#${w.job.id} ${w.job.type} ${w.job.target}` : "idle, waiting for jobs") : `last seen ${ago(w.seenAt)}`}
      </span>
      {w && (quota.search != null || quota.core != null) && (
        <span className={s.cap}>
          GitHub left: {quota.search ?? "?"} search · {quota.core != null ? int(quota.core) : "?"} core
        </span>
      )}
    </div>
  );
}

function Runs({ runs, runId, onPick, onCancel, busy }: { runs: Run[]; runId: number | null; onPick: (id: number) => void; onCancel: (id: number) => void; busy: string | null }) {
  return (
    <Panel title="Runs">
      {!runs.length && <Empty title="No runs yet." text="Discovery starts from Corpus, builds from Release." />}
      <div className={s.tableWrap} hidden={!runs.length}>
        <table className={s.table}>
          <thead>
            <tr>
              <th>#</th>
              <th>Run</th>
              <th>Status</th>
              <th style={{ width: "28%" }}>Progress</th>
              <th>Started</th>
              <th />
            </tr>
          </thead>
          <tbody>
            {runs.map((r) => (
              <tr key={r.id} onClick={() => onPick(r.id)} style={{ cursor: "pointer", background: r.id === runId ? "var(--accent-soft)" : undefined }}>
                <td className={s.mono}>{r.id}</td>
                <td>{r.label}</td>
                <td>
                  <Pill status={r.status} />
                </td>
                <td>
                  <Bar value={runProgress(r)} done={r.status === "done"} />
                  <div className={s.cap} style={{ marginTop: 4 }}>
                    {r.finished} of {r.total} jobs{r.counts.failed ? ` · ${r.counts.failed} failed` : ""}
                    {r.counts.running ? ` · ${r.counts.running} running` : ""}
                  </div>
                </td>
                <td className={s.cap}>{ago(r.startedAt)}</td>
                <td>
                  {r.status === "running" && (
                    <div className={s.rowActions}>
                      <button
                        type="button"
                        className={cx(s.btn, s.sm)}
                        disabled={busy !== null}
                        onClick={(e) => {
                          e.stopPropagation();
                          onCancel(r.id);
                        }}
                      >
                        Cancel
                      </button>
                    </div>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </Panel>
  );
}

function Jobs({ runId, onClearRun, onChanged }: { runId: number | null; onClearRun: () => void; onChanged: () => void }) {
  const filter = useUrlChoice<Filter>("status", STATUSES);
  const offset = ((useUrlInt("page", 1) ?? 1) - 1) * LIMIT;
  const action = useAction();
  const query = { status: filter === "all" ? null : filter, runId, offset, limit: LIMIT };
  const jobs = useResource((signal) => api.jobs(query, { signal }), JSON.stringify(query), POLL);
  const after = () => {
    jobs.reload();
    onChanged();
  };

  return (
    <Panel title="Jobs" aside={jobs.data && <span className={s.cap}>{int(jobs.data.total)} jobs</span>}>
      <div className={s.toolbar}>
        <Segmented value={filter} options={FILTERS} onChange={(v) => writeParams({ status: v === "all" ? null : v, page: null })} label="Job status" />
        {runId !== null && (
          <button type="button" className={cx(s.chip, s.chipOn)} onClick={onClearRun}>
            Run #{runId} <span aria-hidden>×</span>
          </button>
        )}
      </div>
      <Notice notice={action.notice} onClose={action.clear} />
      <LoadState resource={jobs} what="the jobs" compact />
      {firstLoad(jobs) && <SkeletonTable cols={JOB_COLS} rows={8} />}
      <Stale on={jobs.stale}>
      <div className={s.tableWrap} hidden={!jobs.data?.items.length}>
        <table className={s.table}>
          <thead>
            <tr>
              <th>#</th>
              <th>Type</th>
              <th>Target</th>
              <th>Status</th>
              <th className={s.num}>Tries</th>
              <th>Updated</th>
              <th />
            </tr>
          </thead>
          <tbody>
            {jobs.data?.items.map((j) => (
              <tr key={j.id}>
                <td className={s.mono}>{j.id}</td>
                <td>{j.type}</td>
                <td>
                  <span className={s.mono}>{j.target}</span>
                  {j.status === "done" && <div className={s.cap}>{jobSummary(j)}</div>}
                  {j.error && j.status !== "done" && <div className={s.err}>{j.error}</div>}
                </td>
                <td>
                  <Pill status={j.status} />
                </td>
                <td className={s.num}>
                  {j.attempts}/{MAX_ATTEMPTS}
                </td>
                <td className={s.cap}>{ago(j.updatedAt)}</td>
                <td>
                  <div className={s.rowActions}>
                    {(j.status === "failed" || j.status === "cancelled") && (
                      <button type="button" className={cx(s.btn, s.sm)} disabled={action.busy !== null}
                        onClick={() => action.run(`r:${j.id}`, () => api.retry(j.id), () => `Job #${j.id} is back in the queue.`, after)}>
                        Retry
                      </button>
                    )}
                    {j.status === "pending" && (
                      <button type="button" className={cx(s.btn, s.sm)} disabled={action.busy !== null}
                        onClick={() => action.run(`c:${j.id}`, () => api.cancel(j.id), () => `Job #${j.id} cancelled.`, after)}>
                        Cancel
                      </button>
                    )}
                  </div>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {jobs.data && !jobs.data.items.length && (
        <Empty title="No jobs here.">
          {(filter !== "all" || runId !== null) && (
            <button type="button" className={cx(s.btn, s.sm)} onClick={() => writeParams({ status: null, run: null, page: null })}>
              Show all jobs
            </button>
          )}
        </Empty>
      )}
      {jobs.data && <Pager total={jobs.data.total} offset={offset} limit={LIMIT} onPage={(o) => writeParams({ page: o / LIMIT + 1 === 1 ? null : o / LIMIT + 1 })} />}
      </Stale>
    </Panel>
  );
}
