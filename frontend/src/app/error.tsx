"use client";
import { Button } from "@/components/ui/primitives";
export default function ErrorPage({ reset }: {
  error: Error & {
    digest?: string;
  };
  reset: () => void;
}) {
  return <main className="standalone-state">

    <h1>

      {"The page could not render"}

    </h1>

    <p>

      {"Retry this workspace. Persisted research records are available through the API."}

    </p>

    <Button onClick={reset}>

      {"Retry page"}

    </Button>

  </main>;
}
