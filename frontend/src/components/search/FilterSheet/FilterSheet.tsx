"use client";

import { BottomSheet } from "@/components/ui/BottomSheet";
import ui from "@/components/ui/primitives/primitives.module.css";
import { cx } from "@/lib/cx";
import { isSorted, type FilterModel } from "@/lib/search/filters";
import { FilterPanel } from "../FilterPanel";

/** Small screens: the panel in a bottom sheet, opened by FilterButton. */
export function FilterSheet({ open, onClose, f, shown }: { open: boolean; onClose: () => void; f: FilterModel; shown: number }) {
  return (
    <BottomSheet
      open={open}
      onClose={onClose}
      title="Filter & sort"
      footer={
        <>
          <button className={ui.textBtn} onClick={f.clear} disabled={!f.active && !isSorted(f)}>
            Reset
          </button>
          <button className={cx(ui.btn, ui.primary)} onClick={onClose}>
            Show {shown.toLocaleString()} {shown === 1 ? "repository" : "repositories"}
          </button>
        </>
      }
    >
      <FilterPanel f={f} />
    </BottomSheet>
  );
}
