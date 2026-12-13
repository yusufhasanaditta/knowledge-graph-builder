import { Suspense } from "react";
import { SessionView } from "@/components/session/SessionView";

function Shell() {
  return (
    <div className="flex h-full flex-col" aria-busy="true">
      <div className="h-12 border-b border-line bg-surface" />
      <div className="flex flex-1">
        <div className="flex-1" />
        <div className="hidden w-[380px] border-l border-line bg-surface lg:block" />
      </div>
    </div>
  );
}

export default function SessionPage() {
  return (
    <Suspense fallback={<Shell />}>
      <SessionView />
    </Suspense>
  );
}
