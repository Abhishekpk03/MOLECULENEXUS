"use client";
import { useState } from "react";
import { useRouter } from "next/navigation";
import { ArrowRight, Orbit, ShieldCheck } from "lucide-react";
import { clearCache } from "@platform";
import { loginSchema, mutate } from "@/lib/api";
import type { Session } from "@/lib/types";
import { Button, Notice } from "@/components/ui/primitives";
export default function Login() {
  const router = useRouter();
  const [error, setError] = useState(""), [busy, setBusy] = useState(false);
  async function submit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const data = new FormData(event.currentTarget);
    const parsed = loginSchema.safeParse({ email: data.get("email"), password: data.get("password") });
    if (!parsed.success) {
      setError(parsed.error.issues[0].message);
      return;
    }
    setBusy(true);
    setError("");
    try {
      await mutate<Session>("/auth/login", parsed.data);
      clearCache();
      router.replace("/dashboard");
    }
    catch (error) {
      setError(error instanceof Error ? error.message : "Sign in failed.");
    }
    finally {
      setBusy(false);
    }
  }
  return <main className="login-page">

    <section className="login-story">

      <div className="brand">

        <span className="brand-symbol">

          <Orbit size={32} />

        </span>

        <span>

          {"MolecuLens"}

          <strong>

            {"NEXUS"}

          </strong>

        </span>

      </div>

      <div className="login-heading">

        <p className="eyebrow">

          {"A molecular observatory"}

        </p>

        <h1>

          {"Scientific possibility."}

          <br />

          <span>

            {"Human direction."}

          </span>

        </h1>

        <p>

          {"Define targets, explore molecular evidence and guide the next experiment through a traceable discovery workflow."}

        </p>

      </div>

      <div className="login-workflow">

        <div>

          <span className="status-dot lilac" />

          <strong>

            {"Design"}

          </strong>

          <p>

            {"Versioned molecular structures"}

          </p>

        </div>

        <ArrowRight size={19} />

        <div>

          <span className="status-dot cyan" />

          <strong>

            {"Evaluate"}

          </strong>

          <p>

            {"Explainable model decisions"}

          </p>

        </div>

        <ArrowRight size={19} />

        <div>

          <span className="status-dot mint" />

          <strong>

            {"Learn"}

          </strong>

          <p>

            {"Human-reviewed observations"}

          </p>

        </div>

      </div>

      <p className="login-title">

        {"MolecuLens Nexus · A Human-Guided AI Platform for 3D Molecular Design and Adaptive Drug Discovery"}

      </p>

    </section>

    <section className="login-form-panel">

      <div className="login-form-wrap">

        <ShieldCheck className="login-shield" size={27} />

        <h2>

          {"Enter your research workspace"}

        </h2>

        <p>

          {"Sign in with your organisation account."}

        </p>

        <form onSubmit={submit} className="record-form">

          <label className="form-field">

            <span>

              {"Email address"}

            </span>

            <input name="email" type="email" required autoComplete="username" defaultValue="researcher@moleculens.local" />

          </label>

          <label className="form-field">

            <span>

              {"Password"}

            </span>

            <input name="password" type="password" required autoComplete="current-password" />

          </label>

          {error && <div role="alert" className="form-error">

            {error}

          </div>}

          <Button disabled={busy} type="submit">

            {busy ? "Signing in…" : "Sign in"}

            <ArrowRight size={17} />

          </Button>

        </form>

        <Notice tone="lilac">

          {"For local development, the initial account credentials are created in "}

          <code>

            {"backend/runtime/bootstrap.json"}

          </code>

          {"."}

        </Notice>

        <div className="login-security">

          <ShieldCheck size={14} />

          <span>

            {"Organisation isolation · role-based access · auditable decisions"}

          </span>

        </div>

      </div>

    </section>

  </main>;
}
