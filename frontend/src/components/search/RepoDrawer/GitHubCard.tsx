"use client";

import { useState } from "react";
import styles from "./GitHubCard.module.css";

/** The repository's GitHub link preview (the Open Graph card GitHub shows when the link is shared), as one
    clickable card that opens the repo. The image comes from GitHub's own preview service; the first path part is
    only a cache key, so it changes when the repo was last updated. If the image can't load, the link stays. */
export function GitHubCard({ fullName, url, updated }: { fullName: string; url: string; updated?: string }) {
  const [state, setState] = useState<"loading" | "ok" | "failed">("loading");
  const src = `https://opengraph.githubassets.com/${encodeURIComponent(updated || "v1")}/${fullName}`;
  return (
    <a className={styles.card} href={url} target="_blank" rel="noreferrer" aria-label={`Open ${fullName} on GitHub`}>
      {state !== "failed" && (
        <span className={styles.media} data-state={state}>
          {/* external image from GitHub's preview service: next/image would need a remote-pattern config for one tag */}
          {/* eslint-disable-next-line @next/next/no-img-element */}
          <img src={src} alt="" loading="lazy" decoding="async" onLoad={() => setState("ok")} onError={() => setState("failed")} />
        </span>
      )}
      <span className={styles.foot}>
        <svg viewBox="0 0 16 16" width="16" height="16" aria-hidden="true">
          <path
            fill="currentColor"
            d="M8 0C3.58 0 0 3.58 0 8c0 3.54 2.29 6.53 5.47 7.59.4.07.55-.17.55-.38 0-.19-.01-.82-.01-1.49-2.01.37-2.53-.49-2.69-.94-.09-.23-.48-.94-.82-1.13-.28-.15-.68-.52-.01-.53.63-.01 1.08.58 1.23.82.72 1.21 1.87.87 2.33.66.07-.52.28-.87.51-1.07-1.78-.2-3.64-.89-3.64-3.95 0-.87.31-1.59.82-2.15-.08-.2-.36-1.02.08-2.12 0 0 .67-.21 2.2.82.64-.18 1.32-.27 2-.27.68 0 1.36.09 2 .27 1.53-1.04 2.2-.82 2.2-.82.44 1.1.16 1.92.08 2.12.51.56.82 1.27.82 2.15 0 3.07-1.87 3.75-3.65 3.95.29.25.54.73.54 1.48 0 1.07-.01 1.93-.01 2.2 0 .21.15.46.55.38A8.013 8.013 0 0016 8c0-4.42-3.58-8-8-8z"
          />
        </svg>
        <span className={styles.url}>github.com/{fullName}</span>
        <span className={styles.open}>Open ↗</span>
      </span>
    </a>
  );
}
