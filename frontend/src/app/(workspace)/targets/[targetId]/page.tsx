import { TargetDetailPage } from "@/components/pages/targets";
export default async function Target({ params }: {
  params: Promise<{
    targetId: string;
  }>;
}) {
  const { targetId } = await params;
  return <TargetDetailPage targetId={targetId} />;
}
