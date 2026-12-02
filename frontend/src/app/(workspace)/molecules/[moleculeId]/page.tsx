import { MoleculeDetailPage } from "@/components/pages/molecules";
export default async function Molecule({ params }: {
  params: Promise<{
    moleculeId: string;
  }>;
}) {
  const { moleculeId } = await params;
  return <MoleculeDetailPage moleculeId={moleculeId} />;
}
