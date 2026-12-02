"use client";
import { ReactNode, useRef, useState } from "react";
export function ResizableEvidence({ children, drawer, rail }: {
  children: ReactNode;
  drawer: ReactNode;
  rail: ReactNode;
}) {
  const parent = useRef<HTMLDivElement>(null);
  const [width, setWidth] = useState(34);
  function changeWidth(value: number) { const clamped = Math.max(28, Math.min(44, value)); setWidth(clamped); }
  function drag(event: React.PointerEvent<HTMLDivElement>) {
    event.currentTarget.setPointerCapture(event.pointerId);
    function move(moveEvent: PointerEvent) {
      const bounds = parent.current?.getBoundingClientRect();
      if (bounds)
        changeWidth((bounds.right - moveEvent.clientX) / bounds.width * 100);
    }
    function finish() { window.removeEventListener("pointermove", move); window.removeEventListener("pointerup", finish); }
    window.addEventListener("pointermove", move);
    window.addEventListener("pointerup", finish, { once: true });
  }
  return <div className="molecule-workspace" ref={parent}>

    {rail}

    <div className="viewer-workspace">

      {children}

    </div>

    <div className="resize-handle" role="separator" aria-orientation="vertical" aria-label="Resize evidence drawer" aria-valuemin={28} aria-valuemax={44} aria-valuenow={Math.round(width)} tabIndex={0} onPointerDown={drag} onKeyDown={event => {
      if (event.key === "ArrowLeft") {
        event.preventDefault();
        changeWidth(width + 2);
      }
      if (event.key === "ArrowRight") {
        event.preventDefault();
        changeWidth(width - 2);
      }
    }} />

    <aside className="evidence-drawer" style={{ width: `${width}%` }} aria-label="Molecular evidence">

      {drawer}

    </aside>

  </div>;
}
