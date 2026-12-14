"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useRef, type ReactNode } from "react";
import { SiteHeader } from "@/components/ui/SiteHeader";
import { useStuck } from "@/hooks/useStuck";
import { cx } from "@/lib/cx";
import styles from "./AdminShell.module.css";

const SCREENS = [
  { href: "/admin", label: "Corpus", hint: "Slices and repositories" },
  { href: "/admin/pipeline", label: "Pipeline", hint: "Worker, runs and jobs" },
  { href: "/admin/release", label: "Release", hint: "Index versions and snapshots" },
];

/** Admin frame: the public top bar with the three screens in the middle. No login yet: local use only. */
export function AdminShell({ children }: { children: ReactNode }) {
  const path = usePathname();
  const top = useRef<HTMLDivElement>(null);
  const stuck = useStuck(top); // frosted only once content scrolls behind the bar, as on search
  return (
    <div className={styles.shell}>
      <div ref={top} className={cx(styles.top, stuck && styles.stuck)}>
        <SiteHeader href="/admin">
          <nav className={styles.nav} aria-label="Admin screens">
            {SCREENS.map((s) => (
              <Link key={s.href} href={s.href} title={s.hint} aria-current={path === s.href ? "page" : undefined} className={styles.tab}>
                {s.label}
              </Link>
            ))}
          </nav>
        </SiteHeader>
      </div>
      <main className={styles.main}>{children}</main>
    </div>
  );
}
