import Link from "next/link";
export default function NotFound() {
  return <main className="standalone-state">

    <h1>

      {"Workspace not found"}

    </h1>

    <p>

      {"This route is unavailable. Return to your research overview."}

    </p>

    <Link className="button button-primary" href="/dashboard">

      {"Open overview"}

    </Link>

  </main>;
}
