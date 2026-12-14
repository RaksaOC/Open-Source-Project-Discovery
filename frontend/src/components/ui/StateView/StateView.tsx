import type { ReactNode } from "react";
import { cx } from "@/lib/cx";
import { EMPTY_ART } from "./emptyArt";
import { OFFLINE_ART } from "./offlineArt";
import styles from "./StateView.module.css";

const ART = { empty: EMPTY_ART, offline: OFFLINE_ART };

type Props = {
  /** empty: nothing to show (no match, none yet). offline: it couldn't be loaded. */
  art: keyof typeof ART;
  title: string;
  text?: ReactNode;
  /** Buttons: the ways out (retry, clear filters...). */
  children?: ReactNode;
  /** Inside a panel or table rather than filling a page. */
  compact?: boolean;
  alert?: boolean;
};

/** Where content belongs but something is wrong (empty, failed, offline): the illustration, the title, a line on
    why, and the actions, centred. Used by search and the admin alike. */
export function StateView({ art, title, text, children, compact, alert }: Props) {
  return (
    <div className={cx(styles.view, compact && styles.compact)} role={alert ? "alert" : undefined}>
      {/* static, bundled SVG (no user data): inlined so the theme colours and the animation reach its parts */}
      <div className={styles.art} aria-hidden="true" dangerouslySetInnerHTML={{ __html: ART[art] }} />
      <b>{title}</b>
      {text && <p>{text}</p>}
      {children && <div className={styles.actions}>{children}</div>}
    </div>
  );
}
