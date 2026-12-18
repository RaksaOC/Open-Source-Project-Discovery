"use client";

import styles from "./Switch.module.css";

/** An on/off switch with a label to its left. */
export function Switch({ label, on, onChange }: { label: string; on: boolean; onChange: (on: boolean) => void }) {
  return (
    <button type="button" role="switch" aria-checked={on} className={styles.switch} onClick={() => onChange(!on)}>
      <span>{label}</span>
      <span className={styles.track} data-on={on}>
        <span className={styles.knob} />
      </span>
    </button>
  );
}
