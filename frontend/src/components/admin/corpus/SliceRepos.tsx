"use client";

import { useState } from "react";
import { useResource } from "@/hooks/admin/useResource";
import { int } from "@/lib/format";
import { adminServices } from "@/services";
import { Empty, LoadState, Pager, SkeletonList, Stale, firstLoad, styles as s } from "../ui";
import m from "./corpus.module.css";

const api = adminServices.corpus;
const LIMIT = 20;

/** The repositories a slice keeps in the corpus, most stars first (in the slice's side sheet). */
export function SliceRepos({ sliceId }: { sliceId: number }) {
  const [offset, setOffset] = useState(0);
  const query = { q: "", status: "ok" as const, sliceId, offset, limit: LIMIT };
  const repos = useResource((signal) => api.repos(query, { signal }), JSON.stringify(query));
  const page = repos.data;

  return (
    <section className={m.sliceRepos} aria-label="Kept repositories">
      <div className={m.sectionHead}>
        <span className={m.fieldName}>Kept repositories</span>
        {page && <span className={s.cap}>{int(page.total)}</span>}
      </div>
      <LoadState resource={repos} what="the repositories" compact />
      {firstLoad(repos) && <SkeletonList rows={6} />}
      <Stale on={repos.stale}>
      {page && !page.items.length && <Empty title="No repositories kept yet." text="Run discovery to fill this slice." />}
      {page && page.items.length > 0 && (
        <ol className={m.repoList} start={offset + 1}>
          {page.items.map((r) => (
            <li key={r.fullName}>
              <div className={m.repoLine}>
                <a className={m.repoName} href={`https://github.com/${r.fullName}`} target="_blank" rel="noreferrer">
                  {r.fullName}
                </a>
                <span className={s.cap}>★ {int(r.stars)}</span>
              </div>
              {r.description && <div className={m.repoDesc}>{r.description}</div>}
            </li>
          ))}
        </ol>
      )}
      {page && <Pager total={page.total} offset={offset} limit={LIMIT} onPage={setOffset} />}
      </Stale>
    </section>
  );
}
