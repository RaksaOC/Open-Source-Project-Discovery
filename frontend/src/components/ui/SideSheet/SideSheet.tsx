"use client";

import { motion } from "motion/react";
import { useEffect, useRef, type ReactNode } from "react";
import styles from "./SideSheet.module.css";

/* Sheets can stack (a form opened from a list sheet). Escape closes only the top one, and the page behind stays
   still from the first sheet in until the last one out (the scrollbar's width is kept so nothing shifts). */
const open: symbol[] = [];
let restore: (() => void) | null = null;

function lockPage() {
  const { body } = document;
  const before = { overflow: body.style.overflow, paddingRight: body.style.paddingRight };
  const bar = window.innerWidth - document.documentElement.clientWidth;
  body.style.overflow = "hidden";
  if (bar > 0) body.style.paddingRight = `${bar}px`;
  restore = () => Object.assign(body.style, before);
}

/** A panel that slides in from the right over a scrim (the repo drawer's look). Escape, the scrim or the
    close tab closes it. Render it inside <AnimatePresence> so it can slide out.
    Stacking: a sheet opened on top of another gets `back`. It covers the one below exactly (same width, same
    tab position), so its left-arrow tab sits over the lower sheet's close tab. */
export function SideSheet({ title, label, aside, back = false, onClose, children }: { title: ReactNode; label?: string; aside?: ReactNode; back?: boolean; onClose: () => void; children: ReactNode }) {
  const panel = useRef<HTMLDivElement>(null);
  useEffect(() => {
    panel.current?.focus();
  }, []);
  const close = useRef(onClose);
  useEffect(() => {
    close.current = onClose;
  });
  useEffect(() => {
    const me = Symbol("sheet");
    if (!open.length) lockPage();
    open.push(me);
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && open[open.length - 1] === me && close.current();
    window.addEventListener("keydown", onKey);
    return () => {
      window.removeEventListener("keydown", onKey);
      open.splice(open.indexOf(me), 1);
      if (!open.length) {
        restore?.();
        restore = null;
      }
    };
  }, []);

  return (
    <>
      <motion.div className={styles.scrim} onClick={onClose} initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }} />
      <motion.div
        ref={panel}
        className={styles.sheet}
        role="dialog"
        aria-modal="true"
        aria-label={label ?? (typeof title === "string" ? title : undefined)}
        tabIndex={-1}
        initial={{ x: "100%" }}
        animate={{ x: 0 }}
        exit={{ x: "100%", transition: { duration: 0.22 } }}
        transition={{ type: "spring", stiffness: 380, damping: 38 }}
      >
        <button type="button" className={styles.close} onClick={onClose} aria-label={back ? "Back" : "Close"}>
          <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
            {back ? <path d="M19 12H5M11 6l-6 6 6 6" /> : <path d="M6 6l12 12M18 6 6 18" />}
          </svg>
        </button>
        <div className={styles.scroll}>
          <header className={styles.head}>
            <h2>{title}</h2>
            {aside}
          </header>
          {children}
        </div>
      </motion.div>
    </>
  );
}
