"use client";

import type { Repo } from "@/domain/admin";
import type { useAction } from "@/hooks/admin/useAction";
import { cx } from "@/lib/cx";
import { adminServices } from "@/services";
import { styles as s } from "../ui";

const api = adminServices.corpus;

/** Refetch and exclude/include: the same two buttons in a table row and in the repository's panel. */
export function RepoActions({ repo: r, action, onChanged }: { repo: Repo; action: ReturnType<typeof useAction>; onChanged: () => void }) {
  return (
    <>
      <button type="button" className={cx(s.btn, s.sm)} disabled={action.busy !== null}
        onClick={() => action.run(`f:${r.fullName}`, () => api.refetch(r.fullName), (id) => `Refetch of ${r.fullName} queued (run #${id}).`, onChanged)}>
        Refetch
      </button>
      {r.status !== "dropped" && (
        <button type="button" className={cx(s.btn, s.sm)} disabled={action.busy !== null}
          onClick={() => action.run(`x:${r.fullName}`, () => api.setExcluded(r.fullName, r.status === "ok"),
            (x) => (x.status === "excluded" ? `${x.fullName} excluded. It leaves search at the next release.` : `${x.fullName} is back in the corpus.`), onChanged)}>
          {r.status === "ok" ? "Exclude" : "Include"}
        </button>
      )}
    </>
  );
}
