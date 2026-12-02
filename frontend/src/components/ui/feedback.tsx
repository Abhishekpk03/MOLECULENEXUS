"use client";
import { createContext, ReactNode, useContext, useState } from "react";
import { CheckCircle2, CircleAlert, X } from "lucide-react";
import { Button } from "./primitives";
import { invalidate } from "@platform";
type Toast = {
  id: number;
  message: string;
  kind: "success" | "error";
};
const FeedbackContext = createContext<((message: string, kind?: "success" | "error") => void) | null>(null);
export function FeedbackProvider({ children }: {
  children: ReactNode;
}) {
  const [toasts, setToasts] = useState<Toast[]>([]);
  function notify(message: string, kind: "success" | "error" = "success") {
    const id = Date.now() + Math.random(); setToasts(previous => [...previous.slice(-2), {
      id, message, kind
    }]); window.setTimeout(() => setToasts(previous => previous.filter(toast => toast.id !== id)), 6500);
  }
  return <FeedbackContext.Provider value={notify}>

    {children}

    <div className="toast-region" aria-live="polite" aria-atomic="false">

      {toasts.map(toast => <div className={`toast toast-${toast.kind}`} key={toast.id}>

        {toast.kind === "success" ? <CheckCircle2 size={18} />
          : <CircleAlert size={18} />}

        <span>

          {toast.message}

        </span>

        <Button variant="ghost" aria-label="Dismiss notification" onClick={() => setToasts(previous => previous.filter(value => value.id !== toast.id))}>

          <X size={15} />

        </Button>

      </div>)}

    </div>

  </FeedbackContext.Provider>;
}
export function useNotify() {
  const notify = useContext(FeedbackContext);
  if (!notify)
    throw new Error("Feedback provider missing.");
  return notify;
}
export function useAction() {
  const [busy, setBusy] = useState(false);
  const notify = useNotify();
  async function run<T>(operation: () => Promise<T>, success: string, after?: (result: T) => void): Promise<T | undefined> {
    setBusy(true);
    try {
      const result = await operation();
      invalidate();
      notify(success);
      after?.(result);
      return result;
    }
    catch (error) {
      notify(error instanceof Error ? error.message : "The operation failed.", "error");
      return undefined;
    }
    finally {
      setBusy(false);
    }
  }
  return { run, busy };
}
