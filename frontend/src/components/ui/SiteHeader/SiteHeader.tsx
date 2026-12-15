"use client";

import Link from "next/link";
import { useRef, type ReactNode } from "react";
import { cx } from "@/lib/cx";
import { useStuck } from "@/hooks/useStuck";
import { ThemeToggle } from "../ThemeToggle";
import styles from "./SiteHeader.module.css";

type Props = {
  onBrand?: () => void;
  href?: string;
  /** Centre content (the admin's screen tabs). */
  children?: ReactNode;
  /** Content in the middle of the bar, truly centred (the search box, docked after a search on wide screens). */
  center?: ReactNode;
  /** Stay at the top while the page scrolls, frosted once content passes behind. */
  sticky?: boolean;
};

/** Top bar shared by the search page, the tour and the admin: brand, optional centre content (admin tabs, or the
    search box) and the theme switch. */
export function SiteHeader({ onBrand, href = "/", children, center, sticky }: Props) {
  const wrap = useRef<HTMLDivElement>(null);
  const stuck = useStuck(wrap);
  return (
    <div ref={wrap} className={cx(sticky && styles.sticky, sticky && stuck && styles.stuck)}>
      <header className={cx(styles.header, Boolean(children) && styles.withNav, Boolean(center) && styles.withCenter)}>
        <Link
          className={styles.brand}
          href={href}
          onClick={(e) => {
            if (onBrand) {
              e.preventDefault();
              onBrand();
            }
          }}
        >
          <BrandMark />
          <span>Discovery Engine</span>
        </Link>
        {children}
        {center && <div className={styles.center}>{center}</div>}
        <div className={styles.end}>
          <ThemeToggle />
        </div>
      </header>
    </div>
  );
}

export function BrandMark() {
  return (
    <svg viewBox="0 0 28 28" width="26" height="26" aria-hidden="true">
      <circle cx="12" cy="12" r="8.5" fill="none" stroke="var(--accent)" strokeWidth="2" />
      <path d="m18.2 18.2 6.3 6.3" stroke="var(--accent)" strokeWidth="2.4" strokeLinecap="round" />
      <path d="M8.2 10.2h7.6M8.2 13.8h5" stroke="var(--ink)" strokeWidth="1.6" strokeLinecap="round" />
    </svg>
  );
}
