"use client";

import { useEffect, useRef, useState } from "react";
import { useUrlChoice, useUrlInt, useUrlParam, writeParams } from "@/hooks/admin/useUrlParam";
import type { RepoStatus } from "@/domain/admin";
import { useAction } from "@/hooks/admin/useAction";
import { useResource } from "@/hooks/admin/useResource";
import { ago, int } from "@/lib/format";
import { cx } from "@/lib/cx";
import { adminServices } from "@/services";
import { Segmented } from "@/components/ui/Segmented/Segmented";
import { Empty, LoadState, Notice, Pager, Panel, Pill, SkeletonTable, Stale, firstLoad, styles as s } from "../ui";
import m from "./corpus.module.css";

const api = adminServices.corpus;
const LIMIT = 25;
type Filter = "all" | RepoStatus;
const COLS = ["Repository", "Slices", "Language", "Stars", "Fetched", "Status", ""];
const FILTERS: { value: Filter; label: string }[] = [
  { value: "all", label: "All" },
  { value: "ok", label: "Kept" },
  { value: "excluded", label: "Excluded" },
  { value: "dropped", label: "Dropped" },
];

/** Every repository the admin knows about, most stars first: search, filter, exclude, refetch.
    The search, filter and page live in the URL (?q=…&status=…&page=…), replaced as they change, as on search. */
export function RepoTable({ onChanged }: { onChanged: () => void }) {
  const q = useUrlParam("q") ?? "";
  const filter = useUrlChoice<Filter>("status", ["all", "ok", "excluded", "dropped"]);
  const offset = ((useUrlInt("page", 1) ?? 1) - 1) * LIMIT;
  const [text, setText] = useState(q);
  const typed = useRef(q);
  const action = useAction();

  // the box follows the URL (first load, Back/Forward) unless the change came from typing in it
  useEffect(() => {
    if (q !== typed.current.trim()) {
      typed.current = q;
      setText(q);
    }
  }, [q]);
  useEffect(() => {
    const t = text.trim();
    if (t === q) return;
    const id = window.setTimeout(() => writeParams({ q: t, page: null }), 250);
    return () => window.clearTimeout(id);
  }, [text, q]);

  const query = { q, status: filter === "all" ? null : filter, sliceId: null, offset, limit: LIMIT };
  const repos = useResource((signal) => api.repos(query, { signal }), JSON.stringify(query));
  const after = () => {
    repos.reload();
    onChanged();
  };

  return (
    <Panel id="repos" title="Repositories" aside={repos.data && <span className={s.cap}>{int(repos.data.total)} match</span>}>
      <div className={s.toolbar}>
        <input className={s.input} type="search" value={text} onChange={(e) => {
            typed.current = e.target.value;
            setText(e.target.value);
          }} placeholder="Search name or description" aria-label="Search repositories" />
        <Segmented value={filter} options={FILTERS} onChange={(v) => writeParams({ status: v === "all" ? null : v, page: null })} label="Status" />
      </div>
      <Notice notice={action.notice} onClose={action.clear} />
      <LoadState resource={repos} what="the repositories" compact />
      {firstLoad(repos) && <SkeletonTable cols={COLS} rows={8} />}
      <Stale on={repos.stale}>
      <div className={s.tableWrap} hidden={!repos.data?.items.length}>
        <table className={s.table}>
          <thead>
            <tr>
              <th>Repository</th>
              <th>Slices</th>
              <th>Language</th>
              <th className={s.num}>Stars</th>
              <th>Fetched</th>
              <th>Status</th>
              <th />
            </tr>
          </thead>
          <tbody>
            {repos.data?.items.map((r) => (
              <tr key={r.fullName}>
                <td>
                  <a className={m.repoName} href={`https://github.com/${r.fullName}`} target="_blank" rel="noreferrer">
                    {r.fullName}
                  </a>
                  {r.description && <div className={m.desc}>{r.description}</div>}
                </td>
                <td className={s.cap} title={r.slices.join("\n")}>
                  {r.slices.slice(0, 2).join(", ") || "none"}
                  {r.slices.length > 2 && ` +${r.slices.length - 2} more`}
                </td>
                <td>{r.language === "not specified" ? "–" : r.language}</td>
                <td className={s.num}>{int(r.stars)}</td>
                <td className={s.cap}>{r.lastFetchedAt ? ago(r.lastFetchedAt) : "V1 import"}</td>
                <td>
                  <Pill status={r.status} label={r.status === "ok" ? "in corpus" : r.status} />
                  {r.dropReason && r.status !== "ok" && <div className={s.cap}>{r.dropReason}</div>}
                </td>
                <td>
                  <div className={s.rowActions}>
                    <button type="button" className={cx(s.btn, s.sm)} disabled={action.busy !== null}
                      onClick={() => action.run(`f:${r.fullName}`, () => api.refetch(r.fullName), (id) => `Refetch of ${r.fullName} queued (run #${id}).`, after)}>
                      Refetch
                    </button>
                    {r.status !== "dropped" && (
                      <button type="button" className={cx(s.btn, s.sm)} disabled={action.busy !== null}
                        onClick={() => action.run(`x:${r.fullName}`, () => api.setExcluded(r.fullName, r.status === "ok"),
                          (x) => (x.status === "excluded" ? `${x.fullName} excluded. It leaves search at the next release.` : `${x.fullName} is back in the corpus.`), after)}>
                        {r.status === "ok" ? "Exclude" : "Include"}
                      </button>
                    )}
                  </div>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {repos.data && !repos.data.items.length && (
        <Empty title="No repositories match." text={q || filter !== "all" ? "Try another search or status." : undefined}>
          {(q || filter !== "all") && (
            <button type="button" className={cx(s.btn, s.sm)} onClick={() => writeParams({ q: null, status: null, page: null })}>
              Clear search
            </button>
          )}
        </Empty>
      )}
      {repos.data && <Pager total={repos.data.total} offset={offset} limit={LIMIT} onPage={(o) => writeParams({ page: o / LIMIT + 1 === 1 ? null : o / LIMIT + 1 })} />}
      </Stale>
    </Panel>
  );
}
