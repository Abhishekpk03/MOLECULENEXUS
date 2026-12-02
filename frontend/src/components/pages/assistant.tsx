"use client";

import Link from "next/link";
import { ArrowRight, MessageSquare, Plus, Send, Sparkles } from "lucide-react";
import { useState, type FormEvent } from "react";
import { useResource } from "@platform";
import { mutate, queryString } from "@/lib/api";
import { useResearch } from "../research-context";
import { ProjectRequired } from "../scientific/evidence";
import { labelServices, ResearchSelectors } from "../scientific/research-tools";
import { useAction } from "../ui/feedback";
import { Button, EmptyState, Modal, Panel, QueryBoundary, Status } from "../ui/primitives";

type Thread = { id: string; title: string; project_id: string };
type Turn = {
  id: string; prompt: string; reply: string; provider: string; job_ids: string[];
  context: { molecule?: { name: string; version: number } | null; target?: { symbol: string } | null };
  proposal?: { services: string[]; next_page: string };
};

export function AssistantPage() {
  const { projectId } = useResearch();
  const threads = useResource<{ items: Thread[] }>(`/assistant/threads${queryString({ project_id: projectId })}`, { enabled: Boolean(projectId) });
  const [opened, setOpened] = useState<{ projectId: string; id: string } | null>(null);
  const [prompt, setPrompt] = useState("");
  const [review, setReview] = useState<{ turn: Turn; threadId: string } | null>(null);
  const threadId = opened?.projectId === projectId ? opened.id : threads.data?.items[0]?.id || "";
  const detail = useResource<{ thread: Thread; turns: Turn[] }>(`/assistant/threads/${threadId}`, { enabled: Boolean(threadId) });
  const action = useAction();
  async function send(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const message = prompt.trim();
    if (!message) return;
    await action.run(() => mutate<{ thread: Thread; turn: Turn }>("/assistant/turns", { project_id: projectId, thread_id: threadId || null, message }), "Research response saved.", result => {
      setOpened({ projectId, id: result.thread.id });
      setPrompt("");
    });
  }
  return <div className="page">
    <div className="research-heading"><div><h1>Research assistant</h1><p className="page-description">Ask about your selected evidence or propose a computation.</p></div></div>
    <ProjectRequired>
      <div className="assistant-grid">
        <Panel title="Conversations" action={<Button variant="ghost" aria-label="New conversation" onClick={() => setOpened({ projectId, id: "" })}><Plus size={18} /></Button>}>
          <ul className="assistant-threads">
            {threads.data?.items.map(thread => <li key={thread.id}><button type="button" className={threadId === thread.id ? "active" : ""}
              onClick={() => setOpened({ projectId, id: thread.id })}><MessageSquare size={16} /><span>{thread.title}</span></button></li>)}
            {!threads.data?.items.length && <li className="muted">No conversations yet</li>}
          </ul>
          <div className="panel-body"><ResearchSelectors /></div>
        </Panel>
        <Panel title={detail.data?.thread.title || "New conversation"}>
          <div className="assistant-conversation">
            <QueryBoundary loading={Boolean(threadId) && detail.loading} error={threadId ? detail.error : null} retry={() => void detail.refetch()}>
              {threadId && detail.data?.turns.length ? detail.data.turns.map(turn => <article className="assistant-turn" key={turn.id}>
                <div className="assistant-prompt">{turn.prompt}</div>
                <div className="assistant-reply"><div className="flex-row"><Sparkles size={16} /><Status small value={turn.provider} /></div><p>{turn.reply}</p>
                  <div className="flex-row">
                    {turn.proposal?.next_page && <Link href={`/${turn.proposal.next_page}`} className="text-link">Open workspace <ArrowRight size={14} /></Link>}
                    {!!turn.proposal?.services.length && (turn.job_ids.length ?
                      <Link href="/analysis" className="button button-secondary">View {turn.job_ids.length} queued jobs</Link> :
                      <Button variant="secondary" onClick={() => setReview({ turn, threadId })}>Review proposed checks</Button>)}
                  </div>
                </div>
              </article>) : <EmptyState compact icon={<Sparkles size={26} />} title="Work with your project evidence" description="Select a target and molecule, then ask for an evaluation or a routing explanation." />}
            </QueryBoundary>
            <form className="research-form assistant-input" onSubmit={send}>
              <label>Research request<textarea rows={3} value={prompt} onChange={event => setPrompt(event.target.value)} maxLength={2_000}
                placeholder="Evaluate this molecule" required /></label>
              <Button disabled={action.busy || !prompt.trim()}><Send size={15} />{action.busy ? "Preparing a response…" : "Send request"}</Button>
            </form>
          </div>
        </Panel>
      </div>
    </ProjectRequired>
    <Modal open={Boolean(review)} title="Confirm scientific jobs" onClose={() => setReview(null)}>
      {review && <>
        <p>{review.turn.context.molecule?.name} · version {review.turn.context.molecule?.version}{review.turn.context.target ? ` · ${review.turn.context.target.symbol}` : ""}</p>
        <ul className="compact-status-list">{labelServices(review.turn.proposal?.services || []).map(label => <li key={label}>{label}</li>)}</ul>
        <div className="modal-actions"><Button variant="secondary" onClick={() => setReview(null)}>Cancel</Button>
          <Button disabled={action.busy} onClick={() => void action.run(() => mutate(`/assistant/threads/${review.threadId}/turns/${review.turn.id}/execute`, { confirmed: true }),
            "Confirmed jobs queued.", () => setReview(null))}>Confirm and queue</Button></div>
      </>}
    </Modal>
  </div>;
}
