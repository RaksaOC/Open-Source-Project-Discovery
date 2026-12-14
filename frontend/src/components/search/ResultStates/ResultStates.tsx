import type { SearchError } from "@/hooks/useSearch";
import ui from "@/components/ui/primitives/primitives.module.css";
import { StateView } from "@/components/ui/StateView";

/** No results. "Clear filters" only when filters hide everything. */
export function EmptyState({ hasFilters, onClear }: { hasFilters: boolean; onClear: () => void }) {
  return (
    <StateView art="empty" title="No repositories matched.">
      {hasFilters && (
        <button className={`${ui.btn} ${ui.ghost}`} onClick={onClear}>
          Clear filters
        </button>
      )}
    </StateView>
  );
}

const TITLE: Record<SearchError["kind"], string> = {
  offline: "The search API is offline.",
  failed: "Search failed.",
  unavailable: "Live search isn't ready.",
  invalid: "Try another query.",
};

/** Search failed: no connection (offline, failed) or the empty folder (the query or the index is the problem). */
export function ErrorState({ error, onPreview, onRetry, onBm25 }: { error: SearchError; onPreview: () => void; onRetry: () => void; onBm25?: () => void }) {
  const bm25 = error.kind === "unavailable" && onBm25;
  return (
    <StateView art={error.kind === "offline" || error.kind === "failed" ? "offline" : "empty"} title={TITLE[error.kind]} text={error.message} alert>
      {bm25 && (
        <button className={`${ui.btn} ${ui.primary}`} onClick={onBm25}>
          Search with BM25
        </button>
      )}
      <button className={`${ui.btn} ${bm25 ? ui.ghost : ui.primary}`} onClick={onPreview}>
        Use preview data
      </button>
      <button className={`${ui.btn} ${ui.ghost}`} onClick={onRetry}>
        Try again
      </button>
    </StateView>
  );
}
