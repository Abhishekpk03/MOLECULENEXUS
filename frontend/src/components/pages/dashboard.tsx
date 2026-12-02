"use client";

import Link from "next/link";
import { useState } from "react";
import {
  Activity, ArrowRight, Atom, Calendar, Check, ChevronRight, FlaskConical,
  GitBranch, Lightbulb, Microscope, Pencil, Radar, Scale, Send, Sparkles, Target,
} from "lucide-react";
import { MotionPanel, ScientificChart, useResource } from "@platform";
import { mutate, queryString } from "@/lib/api";
import type { Dashboard, Job, Molecule, PageResult, Target as TargetRecord } from "@/lib/types";
import { useResearch, type ResearchStage } from "../research-context";
import { useAction } from "../ui/feedback";
import { JobInspector, JobList } from "../scientific/evidence";
import { Button, Panel, QueryBoundary, SelectField, Status } from "../ui/primitives";

const stages = [
  { id: "target", label: "Target Loaded", task: "Find or select a protein", href: "/discovery", icon: Target },
  { id: "molecule", label: "Molecule Ready", task: "Register a structure", href: "/molecules", icon: Atom },
  { id: "chemistry", label: "Design", task: "Explore a transformation", href: "/virtual-chemistry", icon: FlaskConical },
  { id: "evaluate", label: "Evaluated", task: "Run scientific analyses", href: "/analysis", icon: Activity },
  { id: "decide", label: "Ranked", task: "Compare candidate evidence", href: "/candidates", icon: GitBranch },
  { id: "validate", label: "Validated", task: "Record an observation", href: "/experiments", icon: Microscope },
  { id: "learn", label: "Learning", task: "Review the next experiment", href: "/active-learning", icon: Radar },
] as const;

const investigateTiles = [
  { label: "Explore Binding Pockets", href: "/targets", icon: Target },
  { label: "Find a Better Inhibitor", href: "/candidates", icon: Sparkles },
  { label: "Analyze ADMET Properties", href: "/analysis", icon: FlaskConical },
  { label: "Design New Molecules", href: "/virtual-chemistry", icon: Pencil },
  { label: "Plan an Experiment", href: "/experiments", icon: Calendar },
] as const;

type GuideTurn = { id: string; prompt: string; reply: string; services?: string[]; executed?: boolean };

export function DashboardPage() {
  const { projectId, selection, busy, update, history } = useResearch();
  const action = useAction();
  const [inspected, setInspected] = useState<Job | null>(null);
  const [guidePrompt, setGuidePrompt] = useState("");
  const [guideThreadId, setGuideThreadId] = useState<string | null>(null);
  const [guideTurns, setGuideTurns] = useState<GuideTurn[]>([]);
  const [guideBusy, setGuideBusy] = useState(false);
  const dashboard = useResource<Dashboard>(`/dashboard${queryString({ project_id: projectId })}`);
  const targets = useResource<PageResult<TargetRecord>>(`/targets${queryString({ project_id: projectId })}`, { enabled: Boolean(projectId) });
  const molecules = useResource<PageResult<Molecule>>(`/molecules${queryString({ project_id: projectId, limit: 100 })}`, { enabled: Boolean(projectId) });
  const target = targets.data?.items.find(item => item.id === selection.target_id);
  const molecule = molecules.data?.items.find(item => item.id === selection.molecule_id);
  const data = dashboard.data;
  const stage = stages.find(item => item.id === selection.stage) || stages[0];
  const project = data?.projects.find(item => item.id === projectId);

  const complete = new Set<ResearchStage>();
  if (target) complete.add("target");
  if (molecule?.smiles) complete.add("molecule");
  if (data?.counts.predictions) complete.add("evaluate");
  if (data?.counts.candidates) complete.add("decide");
  if (data?.learning_loop.observations) complete.add("validate");

  const activeHeadline = project ? project.name : "Create or select a research project";
  const activeSub = target
    ? `Target: ${target.symbol}${molecule ? ` · Molecule: ${molecule.name} (v${selection.molecule_version})` : ""}`
    : "Select a target protein and molecule to begin.";

  const guideChips = target
    ? [
        `Analyze ${target.symbol} binding pockets`,
        `Check ${target.symbol} model readiness`,
        "Compare top candidates",
        "Propose next experiment",
      ]
    : [
        "Import EGFR (P00533)",
        "Search PubChem compounds",
        "Import Delaney ESOL dataset",
        "Check system capabilities",
      ];

  const onboardingSteps = [
    { step: 1, label: "Import Target", href: "/discovery", done: Boolean(target) },
    { step: 2, label: "Add Molecule", href: "/molecules", done: Boolean(molecule?.smiles) },
    { step: 3, label: "Curate & Train", href: "/datasets", done: Boolean(data?.counts.predictions) },
    { step: 4, label: "Rank Candidates", href: "/candidates", done: Boolean(data?.counts.candidates) },
  ];

  async function askGuide(text: string) {
    const message = text.trim();
    if (!message || !projectId || guideBusy) return;
    setGuidePrompt("");
    setGuideBusy(true);
    try {
      const result = await mutate<{
        thread: { id: string };
        turn: { id: string; prompt: string; reply: string; proposal?: { services?: string[] } | null };
      }>("/assistant/turns", { project_id: projectId, thread_id: guideThreadId, message });
      setGuideThreadId(result.thread.id);
      setGuideTurns(prev => [...prev.slice(-3), {
        id: result.turn.id,
        prompt: result.turn.prompt,
        reply: result.turn.reply,
        services: result.turn.proposal?.services,
      }]);
    } finally {
      setGuideBusy(false);
    }
  }

  async function executeGuideTurn(turnId: string) {
    if (!guideThreadId) return;
    await action.run(() => mutate(`/assistant/threads/${guideThreadId}/turns/${turnId}/execute`, { confirmed: true }),
      "Queued assistant scientific jobs.", () => {
        setGuideTurns(prev => prev.map(t => t.id === turnId ? { ...t, executed: true } : t));
        void dashboard.refetch();
      });
  }

  function quickLoadEgfr() {
    if (!projectId) return;
    void action.run(() => mutate<{ target: TargetRecord }>("/discovery/targets", { project_id: projectId, accession: "P00533" }),
      "Imported EGFR (P00533).", async res => {
        await targets.refetch();
        await update({ target_id: res.target.id });
      });
  }

  return <div className="page research-overview">
    <div className="nexus-onboarding-bar" aria-label="Getting started steps">
      {onboardingSteps.map(item => (
        <Link key={item.step} href={item.href} className={`nexus-onboard-step${item.done ? " done" : ""}`}>
          <span className="nexus-onboard-badge">{item.done ? <Check size={13} /> : item.step}</span>
          <span style={{ fontWeight: 600 }}>{item.label}</span>
          <ChevronRight size={14} style={{ marginLeft: "auto", opacity: 0.6 }} />
        </Link>
      ))}
    </div>
    <div className="nexus-home-grid">
      <div>
        <h1 className="nexus-welcome-title">Welcome back, Researcher!</h1>
        <p className="muted" style={{ marginBottom: 14 }}>Your AI research partner is ready.</p>

        <MotionPanel className="nexus-active-banner">
          <div style={{ display: "flex", alignItems: "center", gap: 14, minWidth: 0 }}>
            <span className="research-step-icon" style={{ width: 42, height: 42, borderRadius: 12, background: "rgba(56, 189, 248, 0.14)", border: "1px solid rgba(56, 189, 248, 0.35)" }}>
              <Target size={22} />
            </span>
            <div style={{ minWidth: 0 }}>
              <span className="text-xs muted" style={{ display: "block", textTransform: "uppercase", letterSpacing: "0.06em" }}>Active Project</span>
              <strong style={{ fontSize: 18, display: "block", color: "#FFFFFF" }}>{activeHeadline}</strong>
              <span className="text-xs muted">{activeSub}</span>
            </div>
          </div>
          {projectId ? (
            <div style={{ display: "flex", gap: 10, flexWrap: "wrap", alignItems: "center" }} aria-busy={busy}>
              <SelectField label="Target" value={selection.target_id || ""} onChange={id => void update({ target_id: id || null })}
                options={[{ value: "", label: "Select target" }, ...(targets.data?.items || []).map(item => ({ value: item.id, label: item.symbol }))]} />
              <SelectField label="Molecule" value={selection.molecule_id || ""} onChange={id => void update({ molecule_id: id || null })}
                options={[{ value: "", label: "Select molecule" }, ...(molecules.data?.items || []).map(item => ({ value: item.id, label: `${item.name} · v${item.current_version}` }))]} />
              {!target && (
                <Button disabled={busy || action.busy} onClick={quickLoadEgfr} style={{ alignSelf: "flex-end" }}>
                  <Sparkles size={14} /> Quick-load EGFR (P00533)
                </Button>
              )}
            </div>
          ) : (
            <Link href="/projects" className="button button-primary">Open projects <ArrowRight size={15} /></Link>
          )}
        </MotionPanel>

        <h2 style={{ marginBottom: 12, fontSize: 16 }}>What would you like to investigate today?</h2>
        <div className="nexus-investigate-grid">
          {investigateTiles.map(({ label, href, icon: Icon }) => (
            <Link key={label} href={href} className="nexus-action-tile">
              <Icon size={22} />
              <span>{label}</span>
            </Link>
          ))}
        </div>

        <div className="research-metrics" style={{ marginTop: 8 }}>
          <Link href="/molecules" className="research-metric">
            <span><Atom size={17} />Verified structures</span>
            <strong>{data?.counts.verified_structures ?? "—"}</strong>
            <ChevronRight size={16} className="metric-arrow" />
          </Link>
          <Link href="/analysis" className="research-metric">
            <span><Activity size={17} />Numeric evidence</span>
            <strong>{data?.counts.predictions ?? "—"}</strong>
            <ChevronRight size={16} className="metric-arrow" />
          </Link>
          <Link href="/candidates" className="research-metric">
            <span><GitBranch size={17} />Candidates</span>
            <strong>{data?.counts.candidates ?? "—"}</strong>
            <ChevronRight size={16} className="metric-arrow" />
          </Link>
          <Link href="/experiments" className="research-metric">
            <span><Microscope size={17} />Pending reviews</span>
            <strong>{data?.counts.approvals_pending ?? "—"}</strong>
            <ChevronRight size={16} className="metric-arrow" />
          </Link>
        </div>
      </div>

      <aside className="nexus-guide-card" aria-label="Nexus Guide">
        <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", gap: 10 }}>
          <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
            <span className="nexus-orb" style={{ width: 34, height: 34, borderRadius: "50%", display: "grid", placeItems: "center", background: "radial-gradient(circle, #38BDF8, #7C3AED)" }}>
              <Sparkles size={16} color="#fff" />
            </span>
            <div>
              <strong style={{ display: "block", fontSize: 15 }}>Nexus Guide</strong>
              <span className="text-xs muted">{target ? `${target.symbol} context active` : "Context-aware assistant"}</span>
            </div>
          </div>
          <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
            <div className="nexus-waveform" aria-hidden="true"><span /><span /><span /><span /><span /></div>
            <Link href="/assistant" className="text-link text-xs">Full view <ArrowRight size={13} /></Link>
          </div>
        </div>

        <div className="nexus-chips" aria-label="Suggested prompts">
          {guideChips.map(chip => (
            <button key={chip} type="button" className="nexus-chip" disabled={!projectId || guideBusy} onClick={() => void askGuide(chip)}>
              {chip}
            </button>
          ))}
        </div>

        <div className="nexus-guide-feed">
          {!guideTurns.length && (
            <div className="assistant-reply" style={{ margin: 0, fontSize: 13 }}>
              {target
                ? `Ready with ${target.symbol}${molecule ? ` and ${molecule.name}` : ""}. Click a chip or ask me to analyze pockets, check models, or shortlist candidates.`
                : "Welcome back. Select a target and molecule, or click Quick-load EGFR to begin."}
            </div>
          )}
          {guideTurns.map(turn => (
            <div key={turn.id} style={{ display: "grid", gap: 6 }}>
              <div className="assistant-prompt" style={{ margin: 0, marginLeft: "auto", fontSize: 12, padding: "8px 11px" }}>{turn.prompt}</div>
              <div className="assistant-reply" style={{ margin: 0, fontSize: 12, padding: "10px 12px" }}>
                {turn.reply}
                {!!turn.services?.length && !turn.executed && (
                  <div style={{ marginTop: 8 }}>
                    <Button disabled={action.busy} onClick={() => void executeGuideTurn(turn.id)}>
                      Confirm & queue ({turn.services.join(", ")})
                    </Button>
                  </div>
                )}
              </div>
            </div>
          ))}
          {guideBusy && <div className="nexus-typing-dots" aria-label="Nexus Guide is thinking"><span /><span /><span /></div>}
        </div>

        <div style={{ display: "grid", gap: 8, fontSize: 12 }}>
          <div style={{ display: "flex", alignItems: "center", gap: 8, color: target ? "#34D399" : "#9FB2D9" }}>
            <Check size={14} /> <span>{target ? `Target ${target.symbol} loaded` : "Awaiting target selection"}</span>
          </div>
          <div style={{ display: "flex", alignItems: "center", gap: 8, color: molecule ? "#34D399" : "#9FB2D9" }}>
            <Check size={14} /> <span>{molecule ? `Structure ${molecule.name} pinned` : "Awaiting molecular structure"}</span>
          </div>
          <div style={{ display: "flex", alignItems: "center", gap: 8, color: data?.counts.predictions ? "#34D399" : "#9FB2D9" }}>
            <Check size={14} /> <span>{data?.counts.predictions ? `${data.counts.predictions} scientific predictions stored` : "Ready to evaluate endpoints"}</span>
          </div>
        </div>

        {target && (
          <div style={{ padding: 12, borderRadius: 12, background: "rgba(18, 28, 66, 0.72)", border: "1px solid rgba(56, 189, 248, 0.28)" }}>
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 6 }}>
              <strong style={{ fontSize: 13, color: "#34D399" }}>Active Target Context</strong>
              <span className="text-xs mono muted">{target.uniprot_id || target.symbol}</span>
            </div>
            <p className="text-xs muted" style={{ margin: "0 0 10px" }}>{target.name}</p>
            <Link href={`/targets/${target.id}`} className="button button-primary" style={{ width: "100%", justifyContent: "center" }}>
              View Target & Pockets <ArrowRight size={14} />
            </Link>
          </div>
        )}

        <form onSubmit={event => {
          event.preventDefault();
          void askGuide(guidePrompt);
        }} style={{ display: "flex", gap: 8, marginTop: "auto" }}>
          <input
            value={guidePrompt}
            onChange={event => setGuidePrompt(event.target.value)}
            placeholder={projectId ? "Ask Nexus Guide anything..." : "Select a project to chat..."}
            disabled={!projectId || guideBusy}
            aria-label="Ask Nexus Guide"
            style={{ flex: 1, borderRadius: 10, padding: "10px 12px", border: "1px solid rgba(120, 152, 255, 0.3)" }}
          />
          <Button type="submit" disabled={!projectId || guideBusy || !guidePrompt.trim()} aria-label="Send to Nexus Guide"><Send size={15} /></Button>
        </form>
      </aside>
    </div>

    <QueryBoundary loading={dashboard.loading} error={dashboard.error} retry={() => void dashboard.refetch()}>
      <div className="nexus-bottom-grid">
        <Panel title="Research Timeline" action={<Link className="text-link" href="/analysis">View All <ArrowRight size={14} /></Link>}>
          <nav className="research-path" style={{ gridTemplateColumns: "repeat(4, minmax(0, 1fr))", borderRadius: 12 }} aria-label="Research workflow">
            {stages.slice(0, 4).map(({ id, label, task, href, icon: Icon }) => (
              <Link key={id} href={href} title={task}
                className={stage.id === id ? "research-step current" : "research-step"}
                onClick={() => { if (projectId && !busy) void update({ stage: id }); }}>
                <span className="research-step-icon">{complete.has(id) ? <Check size={16} /> : <Icon size={16} />}</span>
                <span>{label}</span>
              </Link>
            ))}
          </nav>
          <div style={{ padding: "12px 16px" }}>
            <JobList jobs={(data?.jobs || []).slice(0, 3)} emptyTitle="No jobs in this project yet" onInspect={setInspected} />
          </div>
        </Panel>

        <Panel title="Key Insights" action={<Link className="text-link" href="/reports">View Report <ArrowRight size={14} /></Link>}>
          <ul className="compact-status-list">
            {(data?.model_health || []).filter(item => ["descriptors", "activity", "admet", "docking", "public_sources"].includes(item.service)).map(item =>
              <li key={item.service} title={item.setup}>
                <div>
                  <span style={{ display: "block" }}>{item.name}</span>
                  {item.status !== "CONNECTED" && (
                    <small className="muted" style={{ fontSize: 11 }}>
                      {item.service === "docking" ? "Connect Vina adapter to enable" : "Train a baseline in Datasets to enable"}
                    </small>
                  )}
                </div>
                <Status value={item.status} small />
              </li>)}
          </ul>
          {!!data?.chemical_space.length && (
            <div style={{ padding: "0 12px 12px" }}>
              <ScientificChart points={data.chemical_space} xKey="molecular_weight" yKey="logp" xLabel="MW" yLabel="logP" />
            </div>
          )}
        </Panel>

        <Panel title="Quick Actions" action={<Link className="text-link" href="/candidates">View All <ArrowRight size={14} /></Link>}>
          <div style={{ display: "grid", gap: 10, padding: 16 }}>
            <Link href="/candidates" className="button button-secondary" style={{ justifyContent: "flex-start" }}>
              <Scale size={16} color="#38BDF8" /> Compare Candidates
            </Link>
            <Link href="/analysis" className="button button-secondary" style={{ justifyContent: "flex-start" }}>
              <FlaskConical size={16} color="#A78BFA" /> Run ADMET Analysis
            </Link>
            <Link href="/virtual-chemistry" className="button button-secondary" style={{ justifyContent: "flex-start" }}>
              <Lightbulb size={16} color="#FBBF24" /> Explore Alternatives
            </Link>
            {!!history.length && (
              <Button variant="ghost" disabled={busy} onClick={() => void update({ target_id: null, pocket_id: null, molecule_id: null, molecule_version: null, ...history[0].details.previous })}>
                Restore prior context (Rev {history[0].details.revision})
              </Button>
            )}
          </div>
        </Panel>
      </div>
    </QueryBoundary>
    <JobInspector job={inspected} onClose={() => setInspected(null)} />
  </div>;
}
