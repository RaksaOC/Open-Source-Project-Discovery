import type { Metadata } from "next";
import { PipelineScreen } from "@/components/admin/pipeline/PipelineScreen";

export const metadata: Metadata = { title: "Pipeline · Admin" };

export default function PipelinePage() {
  return <PipelineScreen />;
}
