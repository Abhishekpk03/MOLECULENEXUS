"use client";
import { ReactNode } from "react";
import { PlatformProvider } from "@platform";
import { FeedbackProvider } from "./ui/feedback";
export function Providers({ children }: {
  children: ReactNode;
}) {
  return <PlatformProvider>

    <FeedbackProvider>

      {children}

    </FeedbackProvider>

  </PlatformProvider>;
}
