"use client";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { ReactNode, useEffect, useRef, useState } from "react";
import { ArrowRight, Bell, ChevronRight, Command, LogOut, Menu, Mic, Orbit, Search, Send, ShieldCheck, Sparkles, Square, X } from "lucide-react";
import { clearCache, invalidate, useResource, useWorkspace } from "@platform";
import { api, ApiError, mutate } from "@/lib/api";
import { allNavigation, navigation, pageNames } from "@/lib/navigation";
import { interpretVoice, VoiceIntent } from "@/lib/voice";
import { Molecule, Notification, PageResult, Project, Session, Target } from "@/lib/types";
import { Button, ErrorState, LoadingState, Modal, Notice, SearchField } from "./ui/primitives";
import { useAction, useNotify } from "./ui/feedback";
type Recognition = {
  lang: string;
  interimResults: boolean;
  continuous: boolean;
  start: () => void;
  stop: () => void;
  onresult: ((event: {
    results: {
      transcript: string;
    }[][];
  }) => void) | null;
  onerror: ((event: {
    error: string;
  }) => void) | null;
  onend: (() => void) | null;
};
declare global {
  interface Window {
    SpeechRecognition?: new () => Recognition;
    webkitSpeechRecognition?: new () => Recognition;
  }
}
export function AppShell({ children }: {
  children: ReactNode;
}) {
  const router = useRouter(), pathname = usePathname();
  const session = useResource<Session>("/auth/me", { pollInterval: 60000 });
  const projects = useResource<PageResult<Project>>("/projects", { enabled: Boolean(session.data), pollInterval: 30000 });
  const projectValidation = useRef(0);
  const notifications = useResource<PageResult<Notification>>("/notifications", { enabled: Boolean(session.data), pollInterval: 15000 });
  const { projectId, setProjectId, comparison } = useWorkspace();
  const [mobileOpen, setMobileOpen] = useState(false), [commandOpen, setCommandOpen] = useState(false), [notificationsOpen, setNotificationsOpen] = useState(false), [guideOpen, setGuideOpen] = useState(false);
  const [guideInput, setGuideInput] = useState(""), [guideThreadId, setGuideThreadId] = useState<string | null>(null), [guideBusy, setGuideBusy] = useState(false);
  const [guideTurns, setGuideTurns] = useState<{ id: string; prompt: string; reply: string; services?: string[]; executed?: boolean }[]>([]);
  const [command, setCommand] = useState(""), [listening, setListening] = useState(false), [voice, setVoice] = useState<{
    command: string;
    intent: VoiceIntent;
  } | null>(null);
  const [recognizer, setRecognizer] = useState<Recognition | null>(null);
  const molecules = useResource<PageResult<Molecule>>("/molecules?limit=100", { enabled: commandOpen });
  const notify = useNotify(), action = useAction();
  useEffect(() => {
    if (session.error instanceof ApiError && session.error.status === 401)
      router.replace("/login");
  }, [session.error, router]);
  useEffect(() => {
    const items = projects.data?.items;
    if (!items || projects.lastUpdated <= projectValidation.current)
      return;
    projectValidation.current = projects.lastUpdated;
    const userId = session.data?.user.id;
    const previousUser = localStorage.getItem("nexus-user");
    const validProject = items.some(project => project.id === projectId);
    if (userId && previousUser !== userId)
      localStorage.setItem("nexus-user", userId);
    if (items.length && (!validProject || previousUser && previousUser !== userId)) {
      const preferred = session.data?.user.preferences.default_project_id;
      setProjectId(preferred && items.some(project => project.id === preferred) ? preferred : items[0].id);
    }
  }, [projects.data, projects.lastUpdated, projectId, setProjectId, session.data]);
  useEffect(() => {
    function keys(event: KeyboardEvent) {
      if ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === "k") {
        event.preventDefault();
        setCommandOpen(previous => !previous);
      }
      if ((event.metaKey || event.ctrlKey) && event.key === "/") {
        event.preventDefault();
        setGuideOpen(previous => !previous);
      }
      if (event.key === "Escape") {
        setMobileOpen(false);
        setNotificationsOpen(false);
        setGuideOpen(false);
      }
    }
    document.addEventListener("keydown", keys);
    return () => document.removeEventListener("keydown", keys);
  }, []);
  useEffect(() => {
    const user = session.data?.user;
    if (!user)
      return;
    document.documentElement.dataset.density = user.preferences.density || "comfortable";
    document.documentElement.dataset.reducedMotion = String(Boolean(user.preferences.reduced_motion));
  }, [session.data]);
  useEffect(() => () => recognizer?.stop(), [recognizer]);
  function go(href: string) { router.push(href); setMobileOpen(false); setCommandOpen(false); setNotificationsOpen(false); setGuideOpen(false); }
  async function sendGuide(text: string) {
    const message = text.trim();
    if (!message || !projectId || guideBusy) return;
    setGuideInput("");
    setGuideBusy(true);
    try {
      const res = await mutate<{
        thread: { id: string };
        turn: { id: string; prompt: string; reply: string; proposal?: { services?: string[] } | null };
      }>("/assistant/turns", { project_id: projectId, thread_id: guideThreadId, message });
      setGuideThreadId(res.thread.id);
      setGuideTurns(prev => [...prev.slice(-5), { id: res.turn.id, prompt: res.turn.prompt, reply: res.turn.reply, services: res.turn.proposal?.services }]);
    } finally {
      setGuideBusy(false);
    }
  }
  async function executeGuideProposal(turnId: string) {
    if (!guideThreadId) return;
    await action.run(() => mutate(`/assistant/threads/${guideThreadId}/turns/${turnId}/execute`, { confirmed: true }),
      "Queued scientific jobs from Nexus Guide.", () => {
        setGuideTurns(prev => prev.map(t => t.id === turnId ? { ...t, executed: true } : t));
      });
  }
  function startVoice() {
    if (listening) {
      recognizer?.stop();
      setListening(false);
      return;
    }
    const Constructor = window.SpeechRecognition || window.webkitSpeechRecognition;
    if (!Constructor) {
      setVoice({ command: "Voice availability", intent: { type: "unsupported", interpretation: "Speech recognition is unavailable in this browser. The command palette accepts the same text commands." } });
      return;
    }
    const recognition = new Constructor();
    recognition.lang = "en-US";
    recognition.interimResults = false;
    recognition.continuous = false;
    recognition.onresult = event => { const transcript = event.results[0][0].transcript; setVoice({ command: transcript, intent: interpretVoice(transcript) }); };
    recognition.onerror = event => { setListening(false); notify(`Voice input could not start. ${event.error.replaceAll("-", " ")}.`, "error"); };
    recognition.onend = () => setListening(false);
    setRecognizer(recognition);
    setListening(true);
    recognition.start();
  }
  async function executeVoice() {
    if (!voice)
      return;
    const intent = voice.intent;
    if (intent.type === "navigate")
      go(intent.href);
    if (intent.type === "explain")
      go("/model-router");
    if (intent.type === "target_pocket") {
      await action.run(async () => {
        const targets = await api<PageResult<Target>>("/targets?q=EGFR");
        const target = targets.items.find(item => item.project_id === projectId) || targets.items[0];
        if (!target)
          throw new Error("No accessible EGFR target is registered.");
        go(`/targets/${target.id}?view=pocket`);
        return target;
      }, "Opened EGFR structural evidence.");
    }
    if (intent.type === "compare") {
      if (comparison.length < 2)
        notify("Select two or three molecules in the molecular registry to compare.", "error");
      else
        go("/molecules?compare=true");
    }
    if (intent.type === "review" || intent.type === "solubility") {
      const moleculeRoute = pathname.match(/^\/molecules\/([^/]+)$/);
      if (!moleculeRoute) {
        notify("Open a molecule detail page to select the molecular input.", "error");
        setVoice(null);
        return;
      }
      await action.run(async () => {
        const molecule = await api<Molecule>(`/molecules/${moleculeRoute[1]}`);
        if (intent.type === "review")
          return mutate("/candidates", {
            project_id: molecule.project_id, molecule_id: molecule.id, category: "review", scientific_reason: "Researcher requested review through a confirmed voice command."
          });
        return mutate("/jobs", {
          project_id: molecule.project_id, molecule_id: molecule.id, kind: "solubility", parameters: {}
        });
      }, intent.type === "review" ? "Molecule version added to review." : "Solubility job queued. Integration availability will be recorded in the result.");
    }
    setVoice(null);
  }
  useEffect(() => { function expired() { clearCache(); router.replace("/login"); } window.addEventListener("nexus:unauthenticated", expired); return () => window.removeEventListener("nexus:unauthenticated", expired); }, [router]);
  if (session.loading || (session.error instanceof ApiError && session.error.status === 401))
    return <main className="auth-loading">

      <Orbit size={32} />

      <LoadingState label="Opening your research workspace" />

    </main>;
  if (session.error || !session.data)
    return <main className="auth-loading">

      <ErrorState error={session.error || new Error("Session unavailable.")} retry={() => void session.refetch()} />

      <Link href="/login" className="button button-secondary">

        {"Sign in"}

      </Link>

    </main>;
  const activeTitle = pageNames[pathname] || (pathname.startsWith("/molecules/") ? "Molecular evidence" : pathname.startsWith("/targets/") ? "Target evidence" : "Project workspace");
  const parentHref = pathname.startsWith("/molecules/") ? "/molecules" : pathname.startsWith("/targets/") ? "/targets" : pathname.startsWith("/projects/") ? "/projects" : null;
  const matches = allNavigation.filter(item => item.label.toLowerCase().includes(command.toLowerCase()));
  const moleculeMatches = (molecules.data?.items || []).filter(molecule => `${molecule.name} ${molecule.registry_id}`.toLowerCase().includes(command.toLowerCase())).slice(0, 6);
  return <div className="app-shell">

    <a href="#main-content" className="skip-link">

      {"Skip to research workspace"}

    </a>

    {mobileOpen && <button className="mobile-shade" aria-label="Close navigation" onClick={() => setMobileOpen(false)} />}

    <aside className={`sidebar ${mobileOpen ? "sidebar-open" : ""}`} aria-label="Primary navigation">

      <Link href="/dashboard" className="brand">

        <span className="brand-symbol">

          <Orbit size={27} strokeWidth={1.5} />

        </span>

        <span>

          {"MolecuLens"}

          <strong>

            {"NEXUS"}

          </strong>

        </span>

      </Link>

      <nav>

        {navigation.map(group => <div className="nav-group" key={group.label}>

          <p>

            {group.label}

          </p>

          {group.items.map(item => {
            const active = pathname === item.href || pathname.startsWith(`${item.href}/`);
            return <Link key={item.href} href={item.href} className={`nav-link ${active ? "active" : ""}`} aria-current={active ? "page" : undefined} onClick={() => setMobileOpen(false)}>

              <item.icon size={17} strokeWidth={1.7} />

              <span>

                {item.label}

              </span>

              {active && <i aria-hidden="true" />}

            </Link>;
          })}

        </div>)}

      </nav>

      <div className="sidebar-footer">

        <ShieldCheck size={16} />

        <span>

          {"Human-guided research"}

        </span>

        <span className="version-label mono">

          {"v1.0"}

        </span>

      </div>

      <div className="user-profile">

        <div className="avatar">

          {session.data.user.name.split(" ").map(word => word[0]).slice(0, 2).join("")}

        </div>

        <div>

          <strong>

            {session.data.user.name}

          </strong>

          <small>

            {session.data.user.role.replaceAll("_", " ")}

          </small>

        </div>

        <button aria-label="Sign out" onClick={() => void action.run(() => mutate("/auth/logout"), "Signed out.", () => { clearCache(); router.replace("/login"); })}>

          <LogOut size={17} />

        </button>

      </div>

    </aside>

    <div className="app-body">

      <header className="context-bar">

        <div className="header-left">

          <Button variant="ghost" className="mobile-menu" aria-label="Open navigation" onClick={() => setMobileOpen(true)}>

            <Menu size={20} />

          </Button>

          <div className="breadcrumbs" aria-label="Breadcrumb">

            <Link href="/dashboard">

              {"Workspace"}

            </Link>

            <ChevronRight size={13} />

            {parentHref && <>

              <Link href={parentHref}>

                {pageNames[parentHref]}

              </Link>

              <ChevronRight size={13} />

            </>}

            <span>

              {activeTitle}

            </span>

          </div>

        </div>

        <div className="header-actions">

          <label className="project-selector">

            <span className="sr-only">

              {"Active project"}

            </span>

            <select value={projectId} onChange={event => setProjectId(event.target.value)}>

              {!projects.data?.items.length && <option value="">

                {"Select a project"}

              </option>}

              {projects.data?.items.map(project => <option key={project.id} value={project.id}>

                {project.name}

              </option>)}

            </select>

          </label>

          <button className="guide-trigger" onClick={() => setGuideOpen(true)} aria-label="Open Nexus Guide">
            <Sparkles size={14} />
            <span>{"Nexus Guide"}</span>
            <kbd>{"Ctrl /"}</kbd>
          </button>

          <button className="command-trigger" onClick={() => setCommandOpen(true)} aria-label="Search workspaces and molecules">

            <Search size={15} />

            <span>

              {"Search"}

            </span>

            <kbd>

              {"⌘ K"}

            </kbd>

          </button>

          <button className={`icon-button ${listening ? "listening" : ""}`} onClick={startVoice} disabled={!session.data.user.preferences.voice_enabled} title={!session.data.user.preferences.voice_enabled ? "Enable voice commands in Settings" : "Voice command"} aria-label={listening ? "Stop voice input" : "Start voice command"}>

            {listening ? <Square size={16} />
              : <Mic size={17} />}

          </button>

          <div className="notification-anchor">

            <button className="icon-button" aria-label="Open notifications" aria-expanded={notificationsOpen} onClick={() => setNotificationsOpen(previous => !previous)}>

              <Bell size={17} />

              {notifications.data?.items.some(notification => !notification.read) && <i />}

            </button>

            {notificationsOpen && <div className="notification-menu">

              <h2>

                {"Research updates"}

              </h2>

              {notifications.data?.items.length ? notifications.data.items.slice(0, 6).map(notification => <button key={notification.id} onClick={() => { void mutate(`/notifications/${notification.id}/read`).then(() => invalidate("/notifications")); go(notification.href); }}>

                <strong>

                  {notification.title}

                </strong>

                <span>

                  {notification.message}

                </span>

              </button>) : <p>

                {"No research updates yet."}

              </p>}

            </div>}

          </div>

        </div>

      </header>

      <main id="main-content" className="workspace-main" tabIndex={-1}>

        {children}

      </main>

      {guideOpen && (
        <div className="guide-drawer-backdrop" onClick={event => { if (event.target === event.currentTarget) setGuideOpen(false); }}>
          <aside className="guide-drawer" aria-label="Nexus Guide Assistant">
            <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", gap: 10 }}>
              <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
                <Sparkles size={18} color="#38BDF8" />
                <div>
                  <strong style={{ display: "block", fontSize: 15 }}>Nexus Guide</strong>
                  <span className="text-xs muted">Active workspace: {activeTitle}</span>
                </div>
              </div>
              <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
                <Link href="/assistant" className="text-link text-xs" onClick={() => setGuideOpen(false)}>Full view</Link>
                <Button variant="ghost" aria-label="Close Nexus Guide" onClick={() => setGuideOpen(false)}><X size={16} /></Button>
              </div>
            </div>

            <div className="nexus-chips">
              {(pathname.startsWith("/candidates")
                ? ["Compare these candidates", "Explain why top candidate is promising", "What are the biggest limitations?"]
                : pathname.startsWith("/targets")
                  ? ["Find a promising binding pocket", "What should I investigate next?"]
                  : ["What should I investigate next?", "Explain current readiness", "What are the biggest limitations?"]
              ).map(prompt => (
                <button key={prompt} type="button" className="nexus-chip" disabled={!projectId || guideBusy} onClick={() => void sendGuide(prompt)}>
                  {prompt}
                </button>
              ))}
            </div>

            <div style={{ flex: 1, overflowY: "auto", display: "flex", flexDirection: "column", gap: 10 }}>
              {!guideTurns.length && (
                <div className="assistant-reply" style={{ fontSize: 13 }}>
                  Ask anything about your active project, target, molecules, or candidates. Proposed jobs always ask for your confirmation first.
                </div>
              )}
              {guideTurns.map(turn => (
                <div key={turn.id} style={{ display: "grid", gap: 6 }}>
                  <div className="assistant-prompt" style={{ margin: 0, marginLeft: "auto", fontSize: 12.5 }}>{turn.prompt}</div>
                  <div className="assistant-reply" style={{ margin: 0, fontSize: 12.5 }}>
                    {turn.reply}
                    {!!turn.services?.length && !turn.executed && (
                      <div style={{ marginTop: 8 }}>
                        <Button disabled={action.busy} onClick={() => void executeGuideProposal(turn.id)}>
                          Confirm & queue ({turn.services.join(", ")})
                        </Button>
                      </div>
                    )}
                  </div>
                </div>
              ))}
              {guideBusy && <div className="nexus-typing-dots"><span /><span /><span /></div>}
            </div>

            <form onSubmit={event => { event.preventDefault(); void sendGuide(guideInput); }} style={{ display: "flex", gap: 8 }}>
              <input
                value={guideInput}
                onChange={event => setGuideInput(event.target.value)}
                placeholder={projectId ? "Ask Nexus Guide..." : "Select a project first..."}
                disabled={!projectId || guideBusy}
                style={{ flex: 1, borderRadius: 8, padding: "9px 12px", border: "1px solid var(--border-light)" }}
              />
              <Button type="submit" disabled={!projectId || guideBusy || !guideInput.trim()} aria-label="Send message"><Send size={15} /></Button>
            </form>
          </aside>
        </div>
      )}

      <footer className="app-footer">

        <span>

          <span className="status-dot mint" />

          {"Versioned evidence · human decisions"}

        </span>

        <Link href="/governance">

          {"Provenance & governance"}

          <ArrowRight size={12} />

        </Link>

      </footer>

    </div>

    <Modal open={commandOpen} title="Find a workspace or molecule" onClose={() => setCommandOpen(false)} wide>

      <SearchField value={command} onChange={setCommand} placeholder="Search, or type a voice command…" />

      <div className="command-results">

        {command && interpretVoice(command).type !== "unsupported" && <button onClick={() => { setCommandOpen(false); setVoice({ command, intent: interpretVoice(command) }); }}>

          <Command size={18} />

          <span>

            {"Interpret command"}

          </span>

          <ArrowRight size={16} />

        </button>}

        {matches.slice(0, 8).map(item => <button key={item.href} onClick={() => go(item.href)}>

          <item.icon size={18} />

          <span>

            {item.label}

          </span>

          <ChevronRight size={16} />

        </button>)}

        {moleculeMatches.map(molecule => <button key={molecule.id} onClick={() => go(`/molecules/${molecule.id}`)}>

          <Orbit size={18} />

          <span>

            {molecule.name}

            <small className="mono">

              {molecule.registry_id}

            </small>

          </span>

          <ChevronRight size={16} />

        </button>)}

      </div>

    </Modal>

    <Modal open={Boolean(voice)} title="Confirm interpreted command" onClose={() => setVoice(null)}>

      <div className="voice-interpreted">

        <p className="mono">

          {"“"}

          {voice?.command}

          {"”"}

        </p>

        <h3>

          {voice?.intent.interpretation}

        </h3>

        {voice?.intent.type !== "unsupported" && <Notice>

          {"Review the interpreted action before executing it."}

        </Notice>}

      </div>

      <div className="modal-actions">

        <Button variant="secondary" onClick={() => setVoice(null)}>

          {"Close"}

        </Button>

        {voice?.intent.type !== "unsupported" && <Button disabled={action.busy} onClick={() => void executeVoice()}>

          {"Execute command"}

          <ArrowRight size={16} />

        </Button>}

      </div>

    </Modal>

  </div>;
}
