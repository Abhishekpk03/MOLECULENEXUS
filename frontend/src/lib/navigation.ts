import { Activity, Atom, BookOpen, Boxes, BrainCircuit, ClipboardCheck, Database, FlaskConical, FolderKanban, GitBranch, LayoutDashboard, MessageSquare, Microscope, Network, Orbit, Radar, RefreshCw, Search, Settings2, ShieldCheck, Sparkles, Target, Workflow } from "lucide-react";
export const navigation = [
  {
    label: "Workspace", items: [
      {
        href: "/dashboard", label: "Overview", icon: LayoutDashboard
      },
      {
        href: "/projects", label: "Projects", icon: FolderKanban
      },
      {
        href: "/discovery", label: "Find scientific data", icon: Search
      },
      {
        href: "/assistant", label: "Research assistant", icon: MessageSquare
      },
      {
        href: "/targets", label: "Target registry", icon: Target
      },
      {
        href: "/molecules", label: "Molecular registry", icon: Atom
      },
    ]
  },
  {
    label: "Discover", items: [
      {
        href: "/design-studio", label: "Design studio", icon: Sparkles
      },
      {
        href: "/model-observatory", label: "Model observatory", icon: Orbit
      },
      {
        href: "/model-router", label: "Adaptive router", icon: GitBranch
      },
      {
        href: "/analysis", label: "Analysis workspace", icon: Activity
      },
      {
        href: "/virtual-chemistry", label: "Virtual chemistry", icon: FlaskConical
      },
    ]
  },
  {
    label: "Decide & learn", items: [
      {
        href: "/candidates", label: "Candidate portfolio", icon: Boxes
      },
      {
        href: "/experiments", label: "Experiment queue", icon: Microscope
      },
      {
        href: "/active-learning", label: "Active learning", icon: BrainCircuit
      },
      {
        href: "/feedback", label: "Feedback loop", icon: RefreshCw
      },
    ]
  },
  {
    label: "Evidence & control", items: [
      {
        href: "/datasets", label: "Datasets", icon: Database
      },
      {
        href: "/reports", label: "Scientific reports", icon: BookOpen
      },
      {
        href: "/governance", label: "Governance", icon: ShieldCheck
      },
      {
        href: "/settings", label: "Settings", icon: Settings2
      },
    ]
  },
];
export const allNavigation = navigation.flatMap(group => group.items);
export const pageNames: Record<string, string> = Object.fromEntries(allNavigation.map(item => [item.href, item.label]));
export const workflowSteps = ["Target", "Profile", "Design", "Route", "Evaluate", "Reliability", "Chemistry", "Portfolio", "Approve", "Validate", "Learn"];
export const serviceLabels: Record<string, string> = {
  descriptors: "Molecular descriptors", conformers: "3D conformers", activity: "Target activity", binding: "Binding affinity", selectivity: "Selectivity", admet: "ADMET panel", toxicity: "Toxicity", solubility: "Solubility", permeability: "Permeability", stability: "Stability", pkpd: "PK/PD", docking: "Docking", synthesis: "Synthesis feasibility", reaction: "Reaction prediction", retrosynthesis: "Retrosynthesis", uncertainty: "Uncertainty", calibration: "Calibration", ood: "Applicability", activity_cliffs: "Activity cliffs", ranking: "Portfolio ranking", active_learning: "Active learning", generation: "Molecular generation", public_import: "Public-source import", fingerprints: "Fingerprints"
};
export const contextIcons = {
  Network, Radar, Workflow, ClipboardCheck
};
