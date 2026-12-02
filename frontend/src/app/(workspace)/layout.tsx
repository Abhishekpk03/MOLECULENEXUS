import { AppShell } from "@/components/shell";
import { ResearchContextProvider } from "@/components/research-context";
export default function WorkspaceLayout({ children }: {
  children: React.ReactNode;
}) {
  return <ResearchContextProvider><AppShell>{children}</AppShell></ResearchContextProvider>;
}
