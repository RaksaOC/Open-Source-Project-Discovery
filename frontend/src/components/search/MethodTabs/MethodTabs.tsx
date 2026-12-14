"use client";

import { AnimatePresence, motion } from "motion/react";
import { useRef, useState, type FocusEvent, type PointerEvent } from "react";
import type { Method, MethodStatus } from "@/domain/search";
import { cx } from "@/lib/cx";
import { METHOD_INFO, METHOD_ORDER } from "@/domain/search";
import styles from "./MethodTabs.module.css";

const TIP_ID = "method-tip";

/** The ranking-method switch, centred above the results. Methods the server can't run are greyed out.
    Hovering (or keyboard-focusing) a tab shows what the method compares. The tooltip sits outside the
    scrolling tab row so it is never clipped. */
export function MethodTabs({ value, onChange, status = {} }: { value: Method; onChange: (m: Method) => void; status?: Partial<Record<Method, MethodStatus>> }) {
  const wrap = useRef<HTMLDivElement>(null);
  const [tip, setTip] = useState<{ m: Method; x: number } | null>(null);

  const show = (m: Method, el: HTMLElement) => {
    const w = wrap.current?.getBoundingClientRect();
    const b = el.getBoundingClientRect();
    if (w) setTip({ m, x: b.left + b.width / 2 - w.left });
  };
  // mouse hover and keyboard focus only: on touch a tap selects the tab, no tooltip in the way
  const onEnter = (m: Method) => (e: PointerEvent<HTMLButtonElement>) => e.pointerType === "mouse" && show(m, e.currentTarget);
  const onFocus = (m: Method) => (e: FocusEvent<HTMLButtonElement>) => e.currentTarget.matches(":focus-visible") && show(m, e.currentTarget);
  const hide = () => setTip(null);

  const info = tip && METHOD_INFO[tip.m];
  const off = tip && status[tip.m]?.available === false;

  return (
    <div className={styles.wrap} ref={wrap}>
      <div className={styles.tabs} role="radiogroup" aria-label="Ranking method" onScroll={hide}>
        {METHOD_ORDER.map((m) => {
          const disabled = status[m]?.available === false;
          return (
            <button
              key={m}
              role="radio"
              aria-checked={value === m}
              aria-describedby={tip?.m === m ? TIP_ID : undefined}
              aria-disabled={disabled || undefined} // not `disabled`: it still gets hover, so the tooltip can say why
              className={cx(styles.tab, value === m && styles.on, disabled && styles.off)}
              onClick={() => !disabled && (onChange(m), hide())}
              onPointerEnter={onEnter(m)}
              onPointerLeave={hide}
              onFocus={onFocus(m)}
              onBlur={hide}
            >
              {value === m && <motion.span layoutId="method-pill" className={styles.pill} />}
              <span className={styles.text}>{METHOD_INFO[m].label}</span>
            </button>
          );
        })}
      </div>
      <AnimatePresence>
        {tip && info && (
          <motion.div
            key="tip"
            id={TIP_ID}
            role="tooltip"
            className={styles.tip}
            style={{ left: tip.x }}
            initial={{ opacity: 0, y: -4, x: "-50%" }}
            animate={{ opacity: 1, y: 0, x: "-50%" }}
            exit={{ opacity: 0, y: -4, x: "-50%", transition: { duration: 0.12 } }}
            transition={{ duration: 0.18, ease: [0.22, 1, 0.36, 1] }}
          >
            <span className={styles.arrow} aria-hidden="true" />
            <span className={styles.tipHead}>
              <b>{info.label}</b>
              <span className={styles.kind}>{info.kind}</span>
            </span>
            <span className={styles.blurb}>{off ? `Not available right now: ${status[tip.m]?.reason ?? "the server can't run it"}` : info.blurb}</span>
            {tip.m === value && !off && <span className={styles.current}>Ranking these results</span>}
          </motion.div>
        )}
      </AnimatePresence>
    </div>
  );
}
