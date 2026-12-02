"use client";
import { useEffect, useState } from "react";
import { BookOpen, Database, Download, Eye, Fingerprint, KeyRound, Plus, Settings2, ShieldCheck, Users } from "lucide-react";
import { useResource, useWorkspace } from "@platform";
import { api, mutate, queryString } from "@/lib/api";
import { date, humanize, shortHash } from "@/lib/format";
import type { CapabilitiesResponse, Governance, PageResult, Preferences, Report, Session, User } from "@/lib/types";
import { Button, DataPair, EmptyState, Modal, Notice, PageHeading, Panel, QueryBoundary, RecordForm, SelectField, Status, Tabs } from "../ui/primitives";
import { useAction } from "../ui/feedback";
import { ProjectRequired } from "../scientific/evidence";
export function ReportsPage() {
  const { projectId } = useWorkspace();
  const query = useResource<PageResult<Report>>(`/reports${queryString({ project_id: projectId })}`, { enabled: Boolean(projectId) });
  const [creating, setCreating] = useState(false), [inspected, setInspected] = useState<Report | null>(null);
  const action = useAction();
  return <div className="page">

    <PageHeading eyebrow="Reproducible scientific communication" title="Scientific reports" description="Export immutable evidence snapshots with molecular, model, dataset and workflow versions." actions={<Button disabled={!projectId} onClick={() => setCreating(true)}>

      <Plus size={16} />

      {"Create evidence report"}

    </Button>} />

    <ProjectRequired>

      <QueryBoundary loading={query.loading} error={query.error} retry={() => void query.refetch()}>

        <Panel>

          {query.data?.items.length ? query.data.items.map(report => <div className="report-row" key={report.id}>

            <BookOpen size={28} />

            <div>

              <h3>

                {report.name}

              </h3>

              <p>

                {date(report.created_at)}

                {" · "}

                {report.format.toUpperCase()}

                {" · "}

                <code>

                  {shortHash(report.content_hash)}

                </code>

              </p>

            </div>

            <Status value={report.validation_status} small />

            <Button variant="ghost" onClick={() => setInspected(report)} aria-label={`Inspect ${report.name}`}>

              <Eye size={17} />

            </Button>

            <a className="button button-secondary" href={`/api/v1/reports/${report.id}/download`}>

              <Download size={15} />

              {"Export"}

            </a>

          </div>) : <EmptyState icon={<BookOpen size={31} />} title="Create a source-linked evidence report" description="Reports snapshot the project’s molecular versions, predictions, observations, approvals and provenance with a SHA-256 content hash." action={<Button onClick={() => setCreating(true)}>

            {"Create report"}

          </Button>} />}

        </Panel>

      </QueryBoundary>

      <div className="two-column" style={{ marginTop: 22 }}>

        <Panel title="Export formats">

          <div className="panel-body">

            <dl>

              <DataPair label="HTML" value="Readable scientific report with print-to-PDF support" />

              <DataPair label="JSON" value="Full version-pinned evidence and provenance snapshot" />

              <DataPair label="CSV" value="Tabular prediction provenance with spreadsheet-injection protection" />

            </dl>

          </div>

        </Panel>

        <Panel title="Scientific interpretation">

          <div className="panel-body">

            <Notice tone="lilac">

              {"Computational prediction. Experimental validation required."}

            </Notice>

            <p className="muted text-xs" style={{ marginTop: 16 }}>

              {"Reports retain unavailable measurements, QC status and development-fixture labels. A report snapshot establishes reproducibility of records and calculations."}

            </p>

          </div>

        </Panel>

      </div>

    </ProjectRequired>

    <Modal open={creating} title="Create a reproducibility snapshot" onClose={() => setCreating(false)}>

      <RecordForm fields={[{
        name: "name", label: "Report title", required: true
      }, {
        name: "format", label: "Export format", type: "select", options: [{ value: "html", label: "HTML · human-readable report" }, { value: "json", label: "JSON · full scientific snapshot" }, { value: "csv", label: "CSV · prediction evidence table" }]
      }]} submitLabel="Create report" busy={action.busy} onSubmit={values => void action.run(() => mutate("/reports", { ...values, project_id: projectId }), "Evidence report and reproducibility hash created.", () => setCreating(false))} />

    </Modal>

    <Modal open={Boolean(inspected)} title="Report reproducibility record" onClose={() => setInspected(null)}>

      {inspected && <>

        <dl>

          <DataPair label="Title" value={inspected.name} />

          <DataPair label="Created" value={date(inspected.created_at)} />

          <DataPair label="Snapshot SHA-256" value={inspected.content_hash} mono />

          <DataPair label="Validation" value={<Status value={inspected.validation_status} />} />

          <DataPair label="Format" value={inspected.format.toUpperCase()} />

        </dl>

        <a className="button button-primary" style={{ marginTop: 20 }} href={`/api/v1/reports/${inspected.id}/download`}>

          <Download size={16} />

          {"Export this snapshot"}

        </a>

      </>}

    </Modal>

  </div>;
}
export function GovernancePage() {
  const query = useResource<Governance>("/governance");
  const session = useResource<Session>("/auth/me");
  const [tab, setTab] = useState("audit"), [verification, setVerification] = useState<{
    valid: boolean;
    events_checked: number;
    invalid_event_ids: string[];
    limitation: string;
  } | null>(null);
  const action = useAction();
  const data = query.data;
  return <div className="page">

    <PageHeading eyebrow="Traceability & accountable decisions" title="Governance" description="Inspect project-scoped access, source lineage, approval signatures and scientific audit events." actions={<Button variant="secondary" disabled={!session.data?.permissions.includes("admin") || action.busy} onClick={() => void action.run(() => api<{
      valid: boolean;
      events_checked: number;
      invalid_event_ids: string[];
      limitation: string;
    }>("/governance/audit/verify"), "Audit verification completed.", setVerification)}>

      <Fingerprint size={16} />

      {"Verify audit chain"}

    </Button>} />

    <QueryBoundary loading={query.loading} error={query.error} retry={() => void query.refetch()}>

      {data && <>

        <div className="governance-summary">

          <Panel>

            <ShieldCheck size={24} />

            <h2>

              {"Organisation isolation"}

            </h2>

            <p>

              {data.organisation.name}

              {" · membership-scoped scientific records"}

            </p>

          </Panel>

          <Panel>

            <Users size={24} />

            <h2>

              {"Role-based permissions"}

            </h2>

            <p>

              {"Seven scientific and operational roles with enforced API permissions"}

            </p>

          </Panel>

          <Panel>

            <Fingerprint size={24} />

            <h2>

              {"Versioned provenance"}

            </h2>

            <p>

              {"Source, molecular inputs, models, datasets and decisions remain traceable"}

            </p>

          </Panel>

        </div>

        {verification && <div style={{ marginBottom: 22 }}>

          <Notice tone={verification.valid ? "mint" : "coral"}>

            {verification.valid ? `${verification.events_checked} audit events verified.` : `${verification.invalid_event_ids.length} audit events failed verification.`}

            <p style={{ margin: "6px 0 0" }}>

              {verification.limitation}

            </p>

          </Notice>

        </div>}

        <Tabs active={tab} onChange={setTab} tabs={[{
          id: "audit", label: "Audit trail", count: data.audit_events.length
        }, {
          id: "approvals", label: "Approval history", count: data.approvals.length
        }, { id: "roles", label: "Roles & permissions" }, { id: "policies", label: "Data & infrastructure" }]} />

        {tab === "audit" && <Panel>

          <div className="data-table-wrap" tabIndex={0}>

            <table className="data-table">

              <thead>

                <tr>

                  <th>

                    {"Timestamp"}

                  </th>

                  <th>

                    {"Action"}

                  </th>

                  <th>

                    {"Resource"}

                  </th>

                  <th>

                    {"Actor"}

                  </th>

                  <th>

                    {"Event hash"}

                  </th>

                </tr>

              </thead>

              <tbody>

                {data.audit_events.map(event => <tr key={event.id}>

                  <td className="text-xs">

                    {date(event.created_at)}

                  </td>

                  <td>

                    {humanize(event.action)}

                  </td>

                  <td>

                    <span>

                      {humanize(event.resource_type)}

                    </span>

                    <small className="mono muted" style={{ display: "block", fontSize: 9 }}>

                      {event.resource_id.slice(0, 12)}

                    </small>

                  </td>

                  <td className="mono text-xs">

                    {event.user_id?.slice(0, 8) || "System"}

                  </td>

                  <td className="mono text-xs">

                    {shortHash(event.event_hash)}

                  </td>

                </tr>)}

              </tbody>

            </table>

          </div>

        </Panel>}

        {tab === "approvals" && <Panel>

          {data.approvals.length ? <div className="data-table-wrap" tabIndex={0}>

            <table className="data-table">

              <thead>

                <tr>

                  <th>

                    {"Recorded"}

                  </th>

                  <th>

                    {"Resource"}

                  </th>

                  <th>

                    {"Decision"}

                  </th>

                  <th>

                    {"Reason"}

                  </th>

                  <th>

                    {"Signature"}

                  </th>

                </tr>

              </thead>

              <tbody>

                {data.approvals.map(approval => <tr key={approval.id}>

                  <td>

                    {date(approval.created_at)}

                  </td>

                  <td>

                    {approval.resource_type}

                  </td>

                  <td>

                    <Status value={approval.decision} small />

                  </td>

                  <td>

                    {approval.reason}

                  </td>

                  <td className="mono text-xs">

                    {shortHash(approval.signature)}

                  </td>

                </tr>)}

              </tbody>

            </table>

          </div>
            : <EmptyState icon={<ShieldCheck size={27} />} title="No human approvals recorded" description="Candidate, reaction and experiment review decisions appear here with their reason and signature." />}

        </Panel>}

        {tab === "roles" && <Panel title="Permission grants">

          <div className="roles-grid">

            {Object.entries(data.roles).map(([role, permissions]) => <div className="role-card" key={role}>

              <h3>

                {humanize(role)}

              </h3>

              <p>

                {permissions.join(" · ")}

              </p>

            </div>)}

          </div>

        </Panel>}

        {tab === "policies" && <div className="two-column">

          <Panel title="Data governance policies">

            <dl>

              {Object.entries(data.policies).map(([key, value]) => <DataPair key={key} label={humanize(key)} value={String(value)} />)}

            </dl>

          </Panel>

          <Panel title="Infrastructure status">

            <dl>

              {Object.entries(data.infrastructure).map(([key, value]) => <DataPair key={key} label={humanize(key)} value={value} />)}

            </dl>

          </Panel>

        </div>}

      </>}

    </QueryBoundary>

  </div>;
}
export function SettingsPage() {
  const session = useResource<Session>("/auth/me");
  const users = useResource<PageResult<User>>("/users");
  const capabilities = useResource<CapabilitiesResponse>("/capabilities");
  const [tab, setTab] = useState("preferences"), [preferences, setPreferences] = useState<Preferences>({}), [userOpen, setUserOpen] = useState(false), [secretOpen, setSecretOpen] = useState(false);
  const action = useAction();
  const admin = session.data?.permissions.includes("admin");
  useEffect(() => {
    if (session.data)
      setPreferences(session.data.user.preferences);
  }, [session.data]);
  const options = [{
    id: "preferences", label: "Research preferences", icon: Settings2
  }, {
    id: "team", label: "Organisation members", icon: Users
  }, {
    id: "integrations", label: "Scientific integrations", icon: Database
  }, {
    id: "credentials", label: "Encrypted credentials", icon: KeyRound
  }];
  return <div className="page">

    <PageHeading eyebrow="Workspace configuration" title="Settings" description="Configure persistent research preferences, team roles and scientific integration credentials." />

    <QueryBoundary loading={session.loading} error={session.error} retry={() => void session.refetch()}>

      <div className="settings-grid">

        <nav className="settings-menu" aria-label="Settings sections">

          {options.map(option => <button className={tab === option.id ? "active" : ""} key={option.id} onClick={() => setTab(option.id)}>

            <option.icon size={17} />

            {option.label}

          </button>)}

        </nav>

        <div>

          {tab === "preferences" && <Panel title="Interface & scientific workspace">

            <div className="panel-body">

              <div className="setting-row">

                <div>

                  <strong>

                    {"Reduced motion"}

                  </strong>

                  <p>

                    {"Minimise movement in navigation, jobs and workspaces."}

                  </p>

                </div>

                <input aria-label="Reduced motion" type="checkbox" checked={Boolean(preferences.reduced_motion)} onChange={event => setPreferences(previous => ({ ...previous, reduced_motion: event.target.checked }))} />

              </div>

              <div className="setting-row">

                <div>

                  <strong>

                    {"Table density"}

                  </strong>

                  <p>

                    {"Choose the spacing for molecular and experimental records."}

                  </p>

                </div>

                <SelectField label="Density" value={preferences.density || "comfortable"} onChange={value => setPreferences(previous => ({ ...previous, density: value as "comfortable" | "compact" }))} options={[{ value: "comfortable", label: "Comfortable" }, { value: "compact", label: "Compact" }]} />

              </div>

              <div className="setting-row">

                <div>

                  <strong>

                    {"Voice commands"}

                  </strong>

                  <p>

                    {"Use browser speech recognition with interpreted-command confirmation."}

                  </p>

                </div>

                <input aria-label="Enable voice preference" type="checkbox" checked={Boolean(preferences.voice_enabled)} onChange={event => setPreferences(previous => ({ ...previous, voice_enabled: event.target.checked }))} />

              </div>

              <div style={{ marginTop: 22 }}>

                <Button disabled={action.busy} onClick={() => void action.run(() => mutate("/auth/preferences", {
                  reduced_motion: false, density: "comfortable", voice_enabled: false, saved_views: [], default_project_id: null, ...preferences
                }, "PATCH"), "Research preferences saved.")}>

                  {"Save preferences"}

                </Button>

              </div>

            </div>

          </Panel>}

          {tab === "team" && <Panel title="Organisation members" action={<Button variant="secondary" disabled={!admin} onClick={() => setUserOpen(true)}>

            <Plus size={15} />

            {"Create account"}

          </Button>}>

            <div className="member-list">

              {users.data?.items.map(user => <div key={user.id}>

                <div className="avatar">

                  {user.name[0]}

                </div>

                <div>

                  <strong>

                    {user.name}

                  </strong>

                  <p>

                    {user.email}

                  </p>

                </div>

                <Status value={user.role} small />

              </div>)}

            </div>

          </Panel>}

          {tab === "integrations" && <div className="stack">

            {capabilities.data?.items.map(capability => <Panel key={capability.service}>

              <div className="panel-body">

                <div className="flex-row">

                  <h3 style={{ flex: 1, margin: 0 }}>

                    {capability.name}

                  </h3>

                  <Status value={capability.status} />

                </div>

                <p className="muted text-xs" style={{ margin: "14px 0" }}>

                  {capability.description}

                </p>

                <p className="mono muted text-xs">

                  {capability.engine || "Engine unconfigured"}

                  {" · "}

                  {capability.version || "Version unconfigured"}

                </p>

                <Notice tone="lilac">

                  {capability.setup}

                </Notice>

              </div>

            </Panel>)}

          </div>}

          {tab === "credentials" && <Panel title="Scientific service credentials">

            <div className="panel-body">

              <KeyRound className="text-lilac" size={28} />

              <h2 style={{ marginTop: 18 }}>

                {"Authenticated encryption"}

              </h2>

              <p className="muted text-xs">

                {"Credentials are stored with Fernet authenticated encryption. The server requires a deployment encryption key before accepting secrets."}

              </p>

              <Notice>

                {"Saved credentials require an adapter connection check and model validation before a scientific integration can be marked connected."}

              </Notice>

              <Button style={{ marginTop: 22 }} disabled={!admin} onClick={() => setSecretOpen(true)}>

                {"Store encrypted integration key"}

              </Button>

            </div>

          </Panel>}

        </div>

      </div>

    </QueryBoundary>

    <Modal open={userOpen} title="Create an organisation account" onClose={() => setUserOpen(false)}>

      <RecordForm fields={[{
        name: "name", label: "Member name", required: true
      }, {
        name: "email", label: "Email address", type: "email", required: true
      }, {
        name: "password", label: "Initial password · minimum 12 characters", type: "password", required: true
      }, {
        name: "role", label: "Scientific role", type: "select", required: true, options: ["researcher", "computational_chemist", "medicinal_chemist", "laboratory_operator", "reviewer", "project_manager", "administrator"].map(role => ({ value: role, label: humanize(role) }))
      }]} submitLabel="Create account" busy={action.busy} onSubmit={values => void action.run(() => mutate("/users", values), "Organisation account created. Assign project membership in the project workspace.", () => setUserOpen(false))} />

    </Modal>

    <Modal open={secretOpen} title="Store an encrypted service credential" onClose={() => setSecretOpen(false)}>

      <RecordForm fields={[{
        name: "service", label: "Adapter service identifier", required: true, placeholder: "scientific-adapter"
      }, {
        name: "value", label: "API key or credential", required: true, type: "password"
      }]} submitLabel="Encrypt and save" busy={action.busy} onSubmit={values => void action.run(() => mutate("/settings/secrets", values), "Credential encrypted and stored.", () => setSecretOpen(false))} />

    </Modal>

  </div>;
}
