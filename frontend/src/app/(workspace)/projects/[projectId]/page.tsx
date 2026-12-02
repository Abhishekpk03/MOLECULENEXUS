import { ProjectDetailPage } from "@/components/pages/projects";
export default async function Project({ params }: {
  params: Promise<{
    projectId: string;
  }>;
}) {
  const { projectId } = await params;
  return <ProjectDetailPage projectId={projectId} />;
}
