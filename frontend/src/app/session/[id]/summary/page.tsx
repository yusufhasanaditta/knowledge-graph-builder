import { Suspense } from "react";
import { SummaryView } from "@/components/SummaryView";

export default function SummaryPage() {
  return (
    <Suspense fallback={<div className="h-full" aria-busy="true" />}>
      <SummaryView />
    </Suspense>
  );
}
