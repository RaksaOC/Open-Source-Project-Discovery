"use client";

/* Small admin building blocks. Only presentation: no data loading here. */
import { AnimatePresence, motion } from "motion/react";
import { useEffect, useState, type ReactNode } from "react";
import { createPortal } from "react-dom";
import { cx } from "@/lib/cx";
import type { Notice as NoticeT } from "@/hooks/admin/useAction";
import type { Resource } from "@/hooks/admin/useResource";
import { StateView } from "@/components/ui/StateView";
import s from "./admin.module.css";

export { s as styles };

const TONE: Record<string, string | undefined> = {
  ok: s.pillOk, active: s.pillOk, done: s.pillOk, ready: s.pillOk, online: s.pillOk,
  running: s.pillRun, building: s.pillRun, queued: s.pillRun,
  failed: s.pillBad, excluded: s.pillBad, dropped: s.pillBad, offline: s.pillBad,
};

export function Pill({ status, label }: { status: string; label?: string }) {
  return <span className={cx(s.pill, TONE[status])}>{label ?? status}</span>;
}

export function Tile({ label, value, note, warn }: { label: string; value: ReactNode; note?: ReactNode; warn?: boolean }) {
  return (
    <div className={cx(s.tile, warn && s.tileWarn)}>
      <span className={s.label}>{label}</span>
      <b>{value}</b>
      {note && <span className={s.cap}>{note}</span>}
    </div>
  );
}

export function Panel({ title, aside, children, id }: { title?: ReactNode; aside?: ReactNode; children: ReactNode; id?: string }) {
  return (
    <section className={s.panel} id={id}>
      {(title || aside) && (
        <div className={s.panelHead}>
          {typeof title === "string" ? <h2>{title}</h2> : title}
          {aside}
        </div>
      )}
      {children}
    </section>
  );
}

export function ScreenHead({ title, children }: { title: string; children?: ReactNode }) {
  return (
    <div className={s.head}>
      <div>
        <h1>{title}</h1>
      </div>
      {children && <div className={s.actions}>{children}</div>}
    </div>
  );
}

/* Snackbars: how an action went, bottom right, above any open sheet. They share one fixed stack (made on first
   use) so two at once sit one above the other. */
const OK_MS = 5_000;
const BAD_MS = 9_000;

function stack(): HTMLElement {
  let el = document.getElementById("admin-snackbars");
  if (!el) {
    el = document.createElement("div");
    el.id = "admin-snackbars";
    el.className = s.snackStack;
    document.body.appendChild(el);
  }
  return el;
}

function Snackbar({ kind, text, onClose }: { kind: "ok" | "bad"; text: string | null; onClose?: () => void }) {
  const [host, setHost] = useState<HTMLElement | null>(null);
  useEffect(() => setHost(stack()), []);
  useEffect(() => {
    if (!text || !onClose) return;
    const t = setTimeout(onClose, kind === "ok" ? OK_MS : BAD_MS);
    return () => clearTimeout(t);
  }, [text, kind, onClose]);
  if (!host) return null;
  return createPortal(
    <AnimatePresence>
      {text && (
        <motion.div
          key={text}
          className={cx(s.snack, kind === "bad" && s.snackBad)}
          role={kind === "bad" ? "alert" : "status"}
          initial={{ opacity: 0, y: 16, scale: 0.98 }}
          animate={{ opacity: 1, y: 0, scale: 1 }}
          exit={{ opacity: 0, y: 8, transition: { duration: 0.16 } }}
          transition={{ type: "spring", stiffness: 420, damping: 32 }}
        >
          <i aria-hidden="true" />
          <span>{text}</span>
          {onClose && (
            <button type="button" onClick={onClose} aria-label="Dismiss">
              <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" aria-hidden="true">
                <path d="M6 6l12 12M18 6 6 18" />
              </svg>
            </button>
          )}
        </motion.div>
      )}
    </AnimatePresence>,
    host,
  );
}

/** How the last action went: a snackbar that fades on its own (or on Dismiss). */
export function Notice({ notice, onClose }: { notice: NoticeT; onClose: () => void }) {
  return <Snackbar kind={notice?.kind ?? "ok"} text={notice?.text ?? null} onClose={onClose} />;
}

/** A resource that failed to load. Never loaded: the offline illustration in its place, with Try again. Loaded
    before: the last data stays and a snackbar says the refresh failed (it keeps retrying). */
export function LoadState<T>({ resource, what, compact }: { resource: Resource<T>; what: string; compact?: boolean }) {
  if (resource.data !== null) return <Snackbar kind="bad" text={resource.error} />;
  if (!resource.error) return null;
  return (
    <StateView art="offline" title={`Couldn't load ${what}.`} text={resource.error} compact={compact} alert>
      <button type="button" className={cx(s.btn, s.primary)} onClick={resource.reload}>
        Try again
      </button>
    </StateView>
  );
}

/** Nothing to show yet, or nothing matches: the empty illustration, inside a panel. */
export function Empty({ title, text, children }: { title: string; text?: ReactNode; children?: ReactNode }) {
  return (
    <StateView art="empty" title={title} text={text} compact>
      {children}
    </StateView>
  );
}

export function Bar({ value, done }: { value: number; done?: boolean }) {
  return (
    <div className={cx(s.bar, done && s.barDone)} role="progressbar" aria-valuenow={Math.round(value * 100)} aria-valuemin={0} aria-valuemax={100}>
      <i style={{ width: `${Math.max(2, Math.min(100, value * 100))}%` }} />
    </div>
  );
}

export function Pager({ total, offset, limit, onPage }: { total: number; offset: number; limit: number; onPage: (offset: number) => void }) {
  if (!total) return null; // the empty state says so
  const from = total ? offset + 1 : 0;
  const to = Math.min(total, offset + limit);
  return (
    <div className={s.pager}>
      <span className={s.cap}>
        {from.toLocaleString()}–{to.toLocaleString()} of {total.toLocaleString()}
      </span>
      <div className={s.actions}>
        <button type="button" className={cx(s.btn, s.sm)} disabled={offset === 0} onClick={() => onPage(Math.max(0, offset - limit))}>
          Previous
        </button>
        <button type="button" className={cx(s.btn, s.sm)} disabled={to >= total} onClick={() => onPage(offset + limit)}>
          Next
        </button>
      </div>
    </div>
  );
}

/** A button that asks once more inline (no browser dialog) before it acts. */
export function ConfirmButton({ label, confirm, onConfirm, disabled, className }: { label: string; confirm: string; onConfirm: () => void; disabled?: boolean; className?: string }) {
  return (
    <details className={s.confirm}>
      <summary className={cx(s.btn, className)} aria-disabled={disabled}>
        {label}
      </summary>
      <div className={s.confirmBox}>
        <span className={s.cap}>{confirm}</span>
        <button
          type="button"
          className={cx(s.btn, s.sm, s.accent)}
          disabled={disabled}
          onClick={(e) => {
            (e.currentTarget.closest("details") as HTMLDetailsElement).open = false;
            onConfirm();
          }}
        >
          Confirm
        </button>
      </div>
    </details>
  );
}
