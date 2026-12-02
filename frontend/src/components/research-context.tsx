"use client";

import { createContext, useContext, useRef, useState, type ReactNode } from "react";
import { invalidate, useResource, useWorkspace } from "@platform";
import { ApiError, mutate } from "@/lib/api";
import { useNotify } from "./ui/feedback";

export type ResearchStage = "target" | "molecule" | "chemistry" | "evaluate" | "decide" | "validate" | "learn";
export type ResearchSelection = {
  stage: ResearchStage;
  target_id?: string | null;
  pocket_id?: string | null;
  molecule_id?: string | null;
  molecule_version?: number | null;
};
type ContextRecord = {
  selection: ResearchSelection;
  revision: number;
};
type ContextEvent = {
  id: string;
  details: { previous: ResearchSelection; selection: ResearchSelection; revision: number };
};
const initial: ResearchSelection = { stage: "target" };
const ResearchContext = createContext<{
  projectId: string;
  selection: ResearchSelection;
  history: ContextEvent[];
  busy: boolean;
  update: (updates: Partial<ResearchSelection>) => Promise<boolean>;
} | null>(null);

export function ResearchContextProvider({ children }: { children: ReactNode }) {
  const { projectId } = useWorkspace();
  const path = `/workspace/${projectId}`;
  const result = useResource<ContextRecord & { history: ContextEvent[] }>(path, { enabled: Boolean(projectId) });
  const [saved, setSaved] = useState<{ projectId: string; record: ContextRecord } | null>(null);
  const [saving, setSaving] = useState(false);
  const busy = useRef(false);
  const notify = useNotify();
  const record = saved?.projectId === projectId && saved.record.revision > (result.data?.revision ?? 0) ? saved.record : result.data;
  async function update(updates: Partial<ResearchSelection>) {
    if (!projectId || busy.current)
      return false;
    busy.current = true;
    setSaving(true);
    try {
      const next = await mutate<ContextRecord>(path, { revision: record?.revision ?? 0, ...updates }, "PATCH");
      setSaved({ projectId, record: next });
      invalidate(path);
      return true;
    } catch (error) {
      if (error instanceof ApiError && error.status === 409) {
        setSaved(null);
        void result.refetch();
      }
      notify(error instanceof Error ? error.message : "Research selection could not be saved.", "error");
      return false;
    } finally {
      busy.current = false;
      setSaving(false);
    }
  }
  return <ResearchContext.Provider value={{ projectId, selection: record?.selection || initial, history: result.data?.history || [],
    update, busy: saving || Boolean(projectId && result.loading) }}>{children}</ResearchContext.Provider>;
}

export function useResearch() {
  const context = useContext(ResearchContext);
  if (!context)
    throw new Error("Research context requires the workspace layout.");
  return context;
}
