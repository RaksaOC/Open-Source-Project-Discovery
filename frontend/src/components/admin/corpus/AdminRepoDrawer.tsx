"use client";

import type { Repo, RepoDetail } from "@/domain/admin";
import type { ResultView } from "@/domain/search";
import type { useAction } from "@/hooks/admin/useAction";
import { useResource } from "@/hooks/admin/useResource";
import { ago } from "@/lib/format";
import { cx } from "@/lib/cx";
import { adminServices } from "@/services";
import { RepoDrawer, Section } from "@/components/search/RepoDrawer";
import drawer from "@/components/search/RepoDrawer/RepoDrawer.module.css";
import { Pill, styles as s } from "../ui";
import { RepoActions } from "./RepoActions";

type Props = {
  name: string;
  /** The table row, shown while the rest loads; none when opened from a link or a related project. */
  row?: Repo;
  action: ReturnType<typeof useAction>;
  onChanged: () => void;
  onOpen: (name: string) => void;
  onClose: () => void;
};

const known = (v: string) => (v && v !== "not specified" && v !== "NOASSERTION" ? v : undefined);

/** "crm × flask", "crm × vue" → "crm: flask, vue". A topic outside the grid has no framework. */
function bySlice(slices: string[]): string[] {
  const groups = new Map<string, string[]>();
  slices.forEach((x) => {
    const [domain, framework] = x.split(" × ");
    groups.set(domain, [...(groups.get(domain) ?? []), ...(framework ? [framework] : [])]);
  });
  return groups.size ? [...groups].map(([d, f]) => (f.length ? `${d}: ${f.join(", ")}` : d)) : ["none"];
}

/** One repository in the search page's panel, with the admin's status, slices and actions added. */
export function AdminRepoDrawer({ name, row, action, onChanged, onOpen, onClose }: Props) {
  const detail = useResource((signal) => adminServices.corpus.repo(name, { signal }), name);
  const full: RepoDetail | null = detail.data?.fullName === name ? detail.data : null;
  const repo: Repo | null = full ?? row ?? null;
  const after = () => {
    detail.reload();
    onChanged();
  };

  return (
    <RepoDrawer repo={toView(name, repo, full, detail.error)} source="live" openRelated onOpen={onOpen} onClose={onClose}>
      {repo && (
        <>
          <Section title="In the corpus">
            <dl className={drawer.reasons}>
              <div>
                <dt>Status</dt>
                <dd>
                  <Pill status={repo.status} label={repo.status === "ok" ? "in corpus" : repo.status} />
                  {repo.dropReason && repo.status !== "ok" && ` ${repo.dropReason}`}
                </dd>
              </div>
              <div>
                <dt>Slices</dt>
                <dd>
                  {bySlice(repo.slices).map((line) => (
                    <div key={line}>{line}</div>
                  ))}
                </dd>
              </div>
              <div>
                <dt>Fetched</dt>
                <dd>{repo.lastFetchedAt ? ago(repo.lastFetchedAt) : "V1 import"}</dd>
              </div>
            </dl>
          </Section>
          <div className={cx(s.rowActions, drawer.actions)}>
            <RepoActions repo={repo} action={action} onChanged={after} />
          </div>
        </>
      )}
    </RepoDrawer>
  );
}

/** The panel's shape. Before the details arrive, it shows what the row knows. */
function toView(name: string, repo: Repo | null, full: RepoDetail | null, error: string | null): ResultView {
  return {
    full_name: name,
    url: full?.url ?? `https://github.com/${name}`,
    description: repo ? (known(repo.description) ?? "") : (error ?? "Loading…"),
    snippet: "",
    technologies: full?.technologies ?? [],
    complexity: "not specified",
    topics: full?.topics ?? [],
    stars: repo?.stars ?? 0,
    forks: full?.forks ?? 0,
    score: 0,
    reasons: [],
    language: repo ? known(repo.language) : undefined,
    updated: repo?.pushedAt ? repo.pushedAt.slice(0, 10) : undefined,
    license: full ? known(full.license) : undefined,
    methodScores: null,
    methodRanks: null,
    links: full?.links ?? null,
    related: full?.related ?? [],
  };
}
