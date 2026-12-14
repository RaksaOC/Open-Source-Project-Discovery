import type { Metadata } from "next";
import { AdminShell } from "@/components/admin/AdminShell/AdminShell";

export const metadata: Metadata = {
  title: "Admin · Discovery Engine",
  description: "Manage the corpus, the crawl pipeline and index releases.",
  robots: { index: false },
};

export default function AdminLayout({ children }: { children: React.ReactNode }) {
  return <AdminShell>{children}</AdminShell>;
}
