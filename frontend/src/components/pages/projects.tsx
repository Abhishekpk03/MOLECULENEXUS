"use client";
import Link from "next/link";
import { useEffect, useState } from "react";
import { ArrowRight, Atom, CalendarClock, FolderKanban, Pencil, Plus, Target, Users } from "lucide-react";
import { useResource, useWorkspace } from "@platform";
import { mutate, projectSchema, queryString } from "@/lib/api";
import { date, humanize } from "@/lib/format";
import type { PageResult, Project, User } from "@/lib/types";
import { Button, DataPair, EmptyState, Modal, PageHeading, Panel, QueryBoundary, RecordForm, SearchField, Status, Tabs } from "../ui/primitives";
import { useAction } from "../ui/feedback";
const fields = [{
  name: "name", label: "Project name", required: true, placeholder: "EGFR selectivity programme"
}, {
  name: "disease_area", label: "Disease area", placeholder: "Oncology"
}, {
  name: "description", label: "Scientific objectives and context", type: "textarea" as const, placeholder: "Describe the target, hypotheses and experimental evidence needed."
}];
export function ProjectsPage() {
  const [search, setSearch] = useState(""), [open, setOpen] = useState(false);
  const query = useResource<PageResult<Project>>(`/projects${queryString({ q: search })}`);
  const action = useAction(), { setProjectId } = useWorkspace();
  return <div className="page">

    <PageHeading eyebrow="Shared research" title="Projects" description="Define the scientific question and keep molecules, experiments and decisions together." actions={<Button onClick={() => setOpen(true)}>

      <Plus size={16} />

      {"New project"}

    </Button>} />

    <div className="toolbar">

      <SearchField value={search} onChange={setSearch} placeholder="Search research projects…" />

      <span className="muted">

        {query.data?.total || 0}

        {" projects"}

      </span>

    </div>

    <QueryBoundary loading={query.loading} error={query.error} retry={() => void query.refetch()}>

      {query.data?.items.length ? <div className="projects-grid">

        {query.data.items.map(project => <Panel key={project.id} className="project-card">

          <div className="project-card-top">

            <FolderKanban size={26} />

            <Status value={project.status} small />

          </div>

          <p className="eyebrow">

            {project.disease_area || "Research programme"}

          </p>

          <h2>

            <Link href={`/projects/${project.id}`} onClick={() => setProjectId(project.id)}>

              {project.name}

            </Link>

          </h2>

          <p>

            {project.description}

          </p>

          <div className="project-counts">

            <span>

              <Atom size={16} />

              <b>

                {project.molecule_count || 0}

              </b>

              {" molecules"}

            </span>

            <span>

              <Target size={16} />

              <b>

                {project.target_count || 0}

              </b>

              {" targets"}

            </span>

            <span>

              <Users size={16} />

              <b>

                {project.members?.length || 0}

              </b>

              {" members"}

            </span>

          </div>

          <div className="project-card-footer">

            <span>

              {date(project.updated_at)}

            </span>

            <Link className="text-link" href={`/projects/${project.id}`} onClick={() => setProjectId(project.id)}>

              {"Open workspace"}

              <ArrowRight size={16} />

            </Link>

          </div>

        </Panel>)}

      </div>
        : <EmptyState icon={<FolderKanban size={30} />} title="Create a research programme" description="A project anchors target definitions, molecular versions, human approvals and experimental feedback." action={<Button onClick={() => setOpen(true)}>

          {"Create project"}

        </Button>} />}

    </QueryBoundary>

    <Modal open={open} title="Create a research project" onClose={() => setOpen(false)}>

      <RecordForm fields={fields} submitLabel="Create project" busy={action.busy} onSubmit={values => void action.run(async () => { const parsed = projectSchema.parse(values); return mutate<Project>("/projects", parsed); }, "Research project created.", project => { setProjectId(project.id); setOpen(false); })} />

    </Modal>

  </div>;
}
export function ProjectDetailPage({ projectId }: {
  projectId: string;
}) {
  const query = useResource<Project>(`/projects/${projectId}`), users = useResource<PageResult<User>>("/users");
  const [tab, setTab] = useState("overview"), [editing, setEditing] = useState(false), [addingMember, setAddingMember] = useState(false);
  const action = useAction(), { setProjectId } = useWorkspace();
  useEffect(() => {
    if (query.data)
      setProjectId(query.data.id);
  }, [query.data, setProjectId]);
  const project = query.data;
  return <div className="page">

    <PageHeading eyebrow={project?.disease_area || "Project workspace"} title={project?.name || "Research project"} description={project?.description || "Loading the project objectives and scientific workflow."} actions={<Button variant="secondary" onClick={() => setEditing(true)} disabled={!project}>

      <Pencil size={16} />

      {"Edit project"}

    </Button>} />

    <QueryBoundary loading={query.loading} error={query.error} retry={() => void query.refetch()}>

      {project && <>

        <div className="project-detail-summary">

          <Status value={project.status} />

          <span>

            <Atom size={16} />

            {project.molecule_count || 0}

            {" molecular records"}

          </span>

          <span>

            <Users size={16} />

            {project.members?.length || 0}

            {" members"}

          </span>

          <code>

            {project.workflow_version}

          </code>

        </div>

        <Tabs active={tab} onChange={setTab} tabs={[{ id: "overview", label: "Research context" }, {
          id: "molecules", label: "Molecule collections", count: project.molecule_count
        }, {
          id: "experiments", label: "Experiments", count: project.experiment_count
        }, { id: "team", label: "Project members" }, { id: "timeline", label: "Decision timeline" }]} />

        {tab === "overview" && <div className="two-column">

          <Panel title="Target definition">

            {project.targets?.length ? project.targets.map(target => <Link className="target-summary-link" key={target.id} href={`/targets/${target.id}`}>

              <div className="project-icon">

                <Target size={23} />

              </div>

              <div>

                <strong>

                  {target.symbol}

                </strong>

                <p>

                  {target.name}

                </p>

                <small>

                  {target.family}

                </small>

              </div>

              <ArrowRight size={18} />

            </Link>) : <EmptyState compact title="Register a target" description="A target defines the biological context for model selection and experimental interpretation." action={<Link className="button button-secondary" href="/targets">

              {"Open target registry"}

            </Link>} />}

          </Panel>

          <Panel title="Project objectives">

            <dl>

              {Object.entries(project.objectives).map(([key, value]) => <DataPair key={key} label={humanize(key)} value={typeof value === "string" ? value : JSON.stringify(value)} />)}

              {!Object.keys(project.objectives).length && <p className="muted">

                {"Add specific scientific objectives in the project description."}

              </p>}

            </dl>

            <Link className="button button-secondary" href="/design-studio">

              {"Design within this project"}

              <ArrowRight size={16} />

            </Link>

          </Panel>

        </div>}

        {tab === "molecules" && <Panel title="Registered molecular collection">

          {project.molecules?.length ? <div className="list-table">

            {project.molecules.map(molecule => <Link key={molecule.id} href={`/molecules/${molecule.id}`}>

              <code>

                {molecule.registry_id}

              </code>

              <strong>

                {molecule.name}

              </strong>

              <Status value={molecule.validation_status} small />

              <ArrowRight size={15} />

            </Link>)}

          </div>
            : <EmptyState compact title="Build a molecular collection" description="Register SMILES or import molecular files with source attribution." action={<Link href="/molecules" className="button button-primary">

              {"Register molecules"}

            </Link>} />}

        </Panel>}

        {tab === "experiments" && <Panel title="Experimental programme">

          {project.experiments?.length ? <div className="list-table">

            {project.experiments.map(experiment => <Link key={experiment.id} href="/experiments">

              <code>

                {experiment.experiment_id}

              </code>

              <strong>

                {experiment.name}

              </strong>

              <Status value={experiment.status} small />

              <ArrowRight size={15} />

            </Link>)}

          </div>
            : <EmptyState compact icon={<CalendarClock size={23} />} title="No proposed experiments" description="Record the hypothesis, protocol and human approval before tracking validation." action={<Link href="/experiments" className="button button-secondary">

              {"Open experiment queue"}

            </Link>} />}

        </Panel>}

        {tab === "team" && <Panel title="Project members" action={<Button variant="secondary" onClick={() => setAddingMember(true)}>

          <Plus size={15} />

          {"Add member"}

        </Button>}>

          <div className="member-list">

            {project.members?.map(member => {
              const profile = users.data?.items.find(user => user.id === member.user_id);
              return <div key={member.id}>

                <div className="avatar">

                  {profile?.name[0] || "R"}

                </div>

                <div>

                  <strong>

                    {profile?.name || "Research member"}

                  </strong>

                  <p>

                    {profile?.email || member.user_id}

                  </p>

                </div>

                <Status value={member.role} small />

              </div>;
            })}

          </div>

        </Panel>}

        {tab === "timeline" && <Panel title="Scientific decision history">

          <div className="audit-timeline">

            {project.timeline?.map(event => <div key={event.id}>

              <span className="activity-dot" />

              <div>

                <strong>

                  {humanize(event.action)}

                </strong>

                <p>

                  {event.resource_type.replaceAll("_", " ")}

                  {" · "}

                  <code>

                    {event.resource_id.slice(0, 12)}

                  </code>

                </p>

                <time>

                  {date(event.created_at)}

                </time>

              </div>

            </div>)}

          </div>

        </Panel>}

      </>}

    </QueryBoundary>

    <Modal open={editing && Boolean(project)} title="Edit scientific project" onClose={() => setEditing(false)}>

      <RecordForm fields={fields} initial={project ? {
        name: project.name, disease_area: project.disease_area, description: project.description
      } : {}} busy={action.busy} submitLabel="Save project" onSubmit={values => void action.run(() => mutate(`/projects/${projectId}`, values, "PATCH"), "Project context updated.", () => setEditing(false))} />

    </Modal>

    <Modal open={addingMember} title="Assign a project member" onClose={() => setAddingMember(false)}>

      <RecordForm fields={[{
        name: "user_id", label: "Organisation member", type: "select", required: true, options: (users.data?.items || []).map(user => ({ label: `${user.name} · ${user.role}`, value: user.id }))
      }, {
        name: "role", label: "Project role", type: "select", options: ["member", "lead", "reviewer"].map(role => ({ label: role, value: role }))
      }]} submitLabel="Assign member" busy={action.busy} onSubmit={values => void action.run(() => mutate(`/projects/${projectId}/members`, values), "Project membership recorded.", () => setAddingMember(false))} />

    </Modal>

  </div>;
}
