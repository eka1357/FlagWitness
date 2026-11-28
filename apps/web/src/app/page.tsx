import { Suspense } from "react";
import { FlagWitnessWorkspace } from "@/components/workspace/FlagWitnessWorkspace";

export default function HomePage() {
  return (
    <Suspense
      fallback={
        <main className="min-h-screen flex items-center justify-center p-6 text-[var(--muted)]">
          Loading FlagWitness release workspace…
        </main>
      }
    >
      <FlagWitnessWorkspace />
    </Suspense>
  );
}
