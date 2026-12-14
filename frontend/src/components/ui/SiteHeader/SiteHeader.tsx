"use client";

import Link from "next/link";
import type { ReactNode } from "react";
import { ThemeToggle } from "../ThemeToggle";
import styles from "./SiteHeader.module.css";

/** Top bar shared by the search page, the tour and the admin: brand, optional centre content (the admin's
    screen tabs) and the theme switch. */
export function SiteHeader({ onBrand, href = "/", children }: { onBrand?: () => void; href?: string; children?: ReactNode }) {
  return (
    <header className={children ? `${styles.header} ${styles.withNav}` : styles.header}>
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
      <div className={styles.end}>
        <ThemeToggle />
      </div>
    </header>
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
