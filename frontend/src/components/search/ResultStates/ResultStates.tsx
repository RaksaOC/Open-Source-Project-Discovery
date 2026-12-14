import type { SearchError } from "@/hooks/useSearch";
import ui from "@/components/ui/primitives/primitives.module.css";
import { EMPTY_ART } from "./emptyArt";
import styles from "./ResultStates.module.css";

/** No results: the illustration and a title. "Clear filters" only when filters hide everything. */
export function EmptyState({ hasFilters, onClear }: { hasFilters: boolean; onClear: () => void }) {
  return (
    <div className={styles.empty}>
      {/* static, bundled SVG (no user data): inlined so the theme colours and the animation reach its parts */}
      <div className={styles.art} aria-hidden="true" dangerouslySetInnerHTML={{ __html: EMPTY_ART }} />
      <b>No repositories matched.</b>
      {hasFilters && (
        <button className={`${ui.btn} ${ui.ghost}`} onClick={onClear}>
          Clear filters
        </button>
      )}
    </div>
  );
}

export function ErrorState({ error, onPreview, onRetry, onBm25 }: { error: SearchError; onPreview: () => void; onRetry: () => void; onBm25?: () => void }) {
  return (
    <div className={styles.box} role="alert">
      <b>{error.kind === "unavailable" ? "Live search isn't ready." : error.kind === "offline" ? "The search API is offline." : error.kind === "invalid" ? "Try another query." : "Search failed."}</b>
      <p>{error.message}</p>
      <div className={styles.actions}>
        {error.kind === "unavailable" && onBm25 && (
          <button className={`${ui.btn} ${ui.primary}`} onClick={onBm25}>
            Search with BM25
          </button>
        )}
        <button className={`${ui.btn} ${error.kind === "unavailable" && onBm25 ? ui.ghost : ui.primary}`} onClick={onPreview}>
          Use preview data
        </button>
        <button className={`${ui.btn} ${ui.ghost}`} onClick={onRetry}>
          Try again
        </button>
      </div>
    </div>
  );
}
