import type { Metadata } from "next";
import { ReleaseScreen } from "@/components/admin/release/ReleaseScreen";

export const metadata: Metadata = { title: "Release · Admin" };

export default function ReleasePage() {
  return <ReleaseScreen />;
}
