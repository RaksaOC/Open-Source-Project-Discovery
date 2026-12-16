"use client";

import { AnimatePresence } from "motion/react";
import { useCallback, useState } from "react";
import { useUrlSheet } from "@/hooks/admin/useUrlParam";
import { AXIS_LABEL, slicesFor, type Axis } from "@/domain/admin";
import { useAction } from "@/hooks/admin/useAction";
import { useResource } from "@/hooks/admin/useResource";
import { int } from "@/lib/format";
import { adminServices } from "@/services";
import { SideSheet } from "@/components/ui/SideSheet";
import { CompassIcon, EyeIcon } from "../icons";
import { ConfirmButton, LoadState, Notice, Panel, Pill, ScreenHead, SkeletonTiles, Tile, firstLoad, styles as s } from "../ui";
import { AddAxisForm } from "./AddAxisForm";
import { AxesSheet } from "./AxesSheet";
import { DiscoverForm } from "./DiscoverForm";
import { OtherSlices, SliceMatrix, SliceMatrixSkeleton } from "./SliceMatrix";
import { RepoTable } from "./RepoTable";
import { SliceEditor } from "./SliceEditor";

const api = adminServices.corpus;

/** Corpus: what is in the live corpus, by slice, and the repositories themselves.
    Sheets: a slice (from the grid), the domains-and-frameworks list (eye button), and on top of the list either
    Add (a domain, framework or topic) or Discover. The open slice is in the URL (?slice=…), as are the
    repository search, filter and page. */
export function CorpusScreen() {
  const corpus = useResource(() => api.summary(), "corpus", 10_000);
  const action = useAction();
  const slice = useUrlSheet("slice");
  const sliceId = slice.value === null ? null : Number(slice.value);
  const [axesOpen, setAxesOpen] = useState(false);
  const [top, setTop] = useState<{ kind: "add"; axis: Axis } | { kind: "discover" } | null>(null); // over the list
  const c = corpus.data;

  const closeSlice = slice.close;
  const closeAxes = useCallback(() => {
    setAxesOpen(false);
    setTop(null);
  }, []);
  const closeTop = useCallback(() => setTop(null), []);

  const selected = sliceId !== null && c ? (c.slices.find((x) => x.id === sliceId) ?? null) : null;
  const discovered = (runId: number) => `Run #${runId} queued. Follow it on the Pipeline screen.`;
  const activeCount = c ? c.slices.filter((x) => x.status === "active").length : 0;
  const ok = (r: unknown) => r !== undefined;

  const pick = (id: number) => {
    action.clear();
    slice.open(id);
  };

  return (
    <div className={s.screen}>
      <ScreenHead title="Corpus">
        <ConfirmButton
          label="Discover all"
          confirm={`Queue discovery for all ${activeCount} active slices. This uses a lot of GitHub search quota.`}
          disabled={!c || action.busy !== null}
          onConfirm={() => action.run("all", () => api.discover(null), discovered, corpus.reload)}
        />
      </ScreenHead>
      <LoadState resource={corpus} what="the corpus" />
      <Notice notice={action.notice} onClose={action.clear} />

      {firstLoad(corpus) && (
        <>
          <SkeletonTiles labels={["Repositories", "Slices", "Thin slices", "In 2+ slices", "Left out"]} />
          <Panel title="Slices">
            <SliceMatrixSkeleton />
          </Panel>
        </>
      )}

      {c && (
        <>
          <div className={s.tiles}>
            <Tile label="Repositories" value={int(c.repos)} />
            <Tile label="Slices" value={c.slices.length} />
            <Tile label="Thin slices" value={c.thin} warn={c.thin > 0} />
            <Tile label="In 2+ slices" value={int(c.multiSlice)} />
            <Tile label="Left out" value={int(c.excluded + c.dropped)} />
          </div>

          <Panel
            title="Slices"
            aside={
              <button
                type="button"
                className={s.iconBtn}
                onClick={() => {
                  action.clear();
                  setAxesOpen(true);
                }}
                aria-label="Domains and frameworks"
                title="Domains and frameworks"
              >
                <EyeIcon />
              </button>
            }
          >
            <SliceMatrix corpus={c} selected={selected?.id ?? null} onSelect={pick} />
            <OtherSlices corpus={c} selected={selected?.id ?? null} onSelect={pick} />
          </Panel>
        </>
      )}

      {/* loads on its own, beside the summary */}
      {!corpus.error || c ? <RepoTable onChanged={corpus.reload} /> : null}

      <AnimatePresence>
        {selected && (
          <SideSheet key="slice" title={selected.name} aside={<Pill status={selected.status} />} onClose={closeSlice}>
            <SliceEditor
              key={selected.id}
              slice={selected}
              busy={action.busy}
              onSave={(patch) => action.run("save", () => api.updateSlice(selected.id, patch), (x) => `${x.name} saved.`, corpus.reload)}
              onDiscover={() => action.run("discover", () => api.discover([selected.id]), discovered, corpus.reload)}
            />
          </SideSheet>
        )}
        {axesOpen && c && (
          <SideSheet
            key="axes"
            title="Domains and frameworks"
            aside={
              <button
                type="button"
                className={s.iconBtn}
                onClick={() => {
                  action.clear();
                  setTop({ kind: "discover" });
                }}
                aria-label="Discover"
                title="Discover"
              >
                <CompassIcon />
              </button>
            }
            onClose={closeAxes}
          >
            <AxesSheet
              corpus={c}
              busy={action.busy}
              onAdd={(axis: Axis) => {
                action.clear();
                setTop({ kind: "add", axis });
              }}
              onRename={(axis, name, to) =>
                action.run("rename", () => api.renameAxis(axis, name, to), (n) => `Renamed in ${n} ${n === 1 ? "slice" : "slices"}.`, corpus.reload).then(ok)
              }
              onDelete={(axis, name) =>
                action
                  .run("delete", () => api.deleteAxis(axis, name), (r) => `${name} deleted: ${r.slices} ${r.slices === 1 ? "slice" : "slices"}, ${r.dropped} repos leave search at the next release.`, corpus.reload)
                  .then(ok)
              }
            />
          </SideSheet>
        )}
        {top?.kind === "discover" && c && (
          <SideSheet key="discover" title="Discover" back onClose={closeTop}>
            <DiscoverForm
              corpus={c}
              busy={action.busy === "discover"}
              onDiscover={(ids) =>
                action.run("discover", () => api.discover(ids), discovered, corpus.reload).then((x) => {
                  if (x !== undefined) closeTop(); // back to the list; the snackbar says how it went
                })
              }
            />
          </SideSheet>
        )}
        {top?.kind === "add" && c && (
          <SideSheet key="add" title={`Add ${AXIS_LABEL[top.axis]}`} back onClose={closeTop}>
            <AddAxisForm
              key={top.axis}
              axis={top.axis}
              slices={slicesFor(c, top.axis)}
              busy={action.busy === "add"}
              onAdd={(n) =>
                action
                  .run("add", () => api.addAxis(n), (r) => `${n.name.trim()} added: ${r.slices.length} ${r.slices.length === 1 ? "slice" : "slices"}${r.runId ? ", discovery queued" : ""}.`, corpus.reload)
                  .then((x) => {
                  if (x) closeTop(); // back to the list; the snackbar says how it went
                  return Boolean(x);
                })
              }
            />
          </SideSheet>
        )}
      </AnimatePresence>
    </div>
  );
}
