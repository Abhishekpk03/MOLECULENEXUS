"use client";
import { useState } from "react";
import { useWorkspace } from "@platform";
import { mutate } from "@/lib/api";
import type { Dataset, ScientificModel } from "@/lib/types";
import { serviceLabels } from "@/lib/navigation";
import { EmptyState, Modal, Notice, RecordForm, Tabs } from "../ui/primitives";
import { useAction } from "../ui/feedback";

export function ModelManager({ open, onClose, models, datasets }: {
  open: boolean;
  onClose: () => void;
  models: ScientificModel[];
  datasets: Dataset[];
}) {
  const { projectId } = useWorkspace();
  const [tab, setTab] = useState("model");
  const action = useAction();
  const projectModels = models.filter(model => model.project_id === projectId);
  const projectDatasets = datasets.filter(dataset => dataset.project_id === projectId);
  const services = Object.entries(serviceLabels).filter(([key]) => !["public_import"].includes(key));
  return <Modal open={open} title="Register scientific models and evidence" onClose={onClose} wide>
    {!projectId ? <EmptyState title="Select a project first" description="Model and dataset registration requires an authorized project." /> : <>
      <Notice tone="lilac">Register source evidence in the active project. A model version remains unavailable until independent scientific review and an engine connection check.</Notice>
      <Tabs active={tab} onChange={setTab} tabs={[{ id: "model", label: "Model family" }, { id: "dataset", label: "Dataset release" }, { id: "version", label: "Model version" }]} />
      {tab === "model" && <RecordForm submitLabel="Register model family" busy={action.busy} fields={[
        { name: "name", label: "Model name", required: true },
        { name: "family", label: "Model family / architecture", required: true },
        { name: "service", label: "Scientific service", type: "select", required: true, defaultValue: "activity", options: services.map(([value, label]) => ({ value, label })) },
        { name: "supported_properties", label: "Supported endpoints (comma-separated)", required: true, help: "Use exact endpoint names expected from the adapter, for example pIC50 or logS." },
        { name: "description", label: "Scientific purpose and limitations", type: "textarea" },
        { name: "source_url", label: "Model source or publication reference", required: true },
      ]} onSubmit={values => void action.run(() => mutate("/models", { ...values, project_id: projectId,
        supported_properties: values.supported_properties.split(",").map(value => value.trim()).filter(Boolean)
      }), "Model family registered; scientific validation is pending.")} />}
      {tab === "dataset" && <RecordForm submitLabel="Register dataset release" busy={action.busy} fields={[
        { name: "name", label: "Dataset name", required: true }, { name: "version", label: "Immutable dataset release", required: true },
        { name: "source_url", label: "Dataset source reference", required: true }, { name: "license", label: "Dataset license / authorized use", required: true },
        { name: "record_count", label: "Verified source record count (optional)", type: "number", min: 0 },
        { name: "content_hash", label: "Dataset SHA-256 (optional)", help: "Supply the actual file hash; an absent hash remains unavailable." },
      ]} onSubmit={values => void action.run(() => mutate("/datasets", { ...values, project_id: projectId,
        record_count: values.record_count ? Number(values.record_count) : null, content_hash: values.content_hash || null
      }), "Dataset release registered with attribution.")} />}
      {tab === "version" && (projectModels.length && projectDatasets.length ? <RecordForm submitLabel="Register model version for review" busy={action.busy} fields={[
        { name: "model_id", label: "Model in this project", type: "select", required: true, defaultValue: projectModels[0].id, options: projectModels.map(model => ({ value: model.id, label: model.name })) },
        { name: "dataset_id", label: "Pinned dataset release", type: "select", required: true, defaultValue: projectDatasets[0].id, options: projectDatasets.map(dataset => ({ value: dataset.id, label: `${dataset.name} · ${dataset.version}` })) },
        { name: "version", label: "Immutable model version", required: true },
        { name: "validation", label: "Validation evidence JSON", type: "textarea", required: true, defaultValue: "{}", help: "Review requires scaffold_split, temporal_split, external_validation and source_reference. Provide genuine evidence." },
        { name: "calibration", label: "Calibration evidence JSON", type: "textarea", required: true, defaultValue: "{}" },
        { name: "applicability", label: "Applicability/domain evidence JSON", type: "textarea", required: true, defaultValue: "{}" },
        { name: "runtime_seconds", label: "Measured runtime estimate (seconds, optional)", type: "number", min: 0 },
        { name: "cost_usd", label: "Supported runtime cost (USD, optional)", type: "number", min: 0 },
        { name: "source_url", label: "Validation source reference", required: true },
      ]} onSubmit={values => void action.run(() => {
        const { model_id, validation, calibration, applicability, ...fields } = values;
        return mutate(`/models/${model_id}/versions`, { ...fields, validation: JSON.parse(validation), calibration: JSON.parse(calibration), applicability: JSON.parse(applicability),
          runtime_seconds: fields.runtime_seconds ? Number(fields.runtime_seconds) : null, cost_usd: fields.cost_usd ? Number(fields.cost_usd) : null });
      }, "Model version registered for scientific review.")} /> : <EmptyState title="Register a model and dataset in this project" description="A release must pin its model family and dataset. Use the first two tabs to register their source records." />)}
    </>}
  </Modal>;
}
