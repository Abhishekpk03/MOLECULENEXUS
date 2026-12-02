import { createRequire } from "node:module";
import test from "node:test";
import assert from "node:assert/strict";
import React from "react";
import { renderToStaticMarkup } from "react-dom/server";

const require = createRequire(import.meta.url);
require("./loader.cjs");
const { Status, EmptyState, QueryBoundary, Tabs, DataPair } = require("../src/components/ui/primitives.tsx");
const { PredictionEvidence, MolecularPreview } = require("../src/components/scientific/evidence.tsx");
const { measurement } = require("../src/components/scientific/viewer.tsx");
const { interpretVoice } = require("../src/lib/voice.ts");
const { loginSchema, moleculeSchema } = require("../src/lib/api.ts");

const render = (component, properties) => renderToStaticMarkup(React.createElement(component, properties));

test("unavailable status is visible without inventing evidence", () => {
  assert.match(render(Status, { value: "AWAITING SCIENTIFIC VALIDATION" }), /AWAITING SCIENTIFIC VALIDATION/);
  assert.match(render(Status, { value: "unvalidated" }), /status-amber|status-lilac/);
});

test("empty state supplies a scientific next action", () => {
  const markup = render(EmptyState, { title: "No verified structure", description: "Import a source-linked coordinate file.", action: React.createElement("button", {}, "Import SDF") });
  assert.match(markup, /No verified structure/);
  assert.match(markup, /Import SDF/);
});

test("loading and failure states are accessible", () => {
  assert.match(render(QueryBoundary, { loading: true, error: null, retry() {}, children: "Loaded" }), /role="status"/);
  assert.match(render(QueryBoundary, { loading: false, error: new Error("Disconnected API"), retry() {}, children: "Loaded" }), /role="alert"/);
});

test("tabs identify their selected panel", () => {
  const markup = render(Tabs, { tabs: [{ id: "source", label: "Source" }, { id: "prediction", label: "Prediction" }], active: "source", onChange() {} });
  assert.match(markup, /role="tablist"/);
  assert.match(markup, /aria-selected="true"/);
});

test("prediction component displays the entire scientific contract", () => {
  const markup = render(PredictionEvidence, { prediction: {
    id: "fixture-prediction", property: "test_endpoint", value: 1.25, unit: "test_unit", confidence: .8, uncertainty: .2,
    model_name: "Declared component-test fixture", model_version: "test-1", dataset_source: "Component test dataset", dataset_version: "fixture-1",
    ood_status: "unassessed", calibration_status: "unvalidated", model_disagreement: null, created_at: "2026-01-01T00:00:00Z",
    explanation: "A declared test fixture, excluded from scientific learning.", recommended_action: "Validate the experimental endpoint.", validation_status: "development_fixture",
  } });
  for (const text of ["test endpoint", "1.25", "test_unit", "±", "Confidence", "Model version", "Dataset source", "Dataset version", "Applicability / OOD", "Calibration", "Model disagreement", "Timestamp", "Experimental validation required."]) assert.ok(markup.includes(text), text);
});

test("missing structure preview reports its actual availability", () => {
  assert.match(render(MolecularPreview, { molecule: { name: "Public source entry", smiles: null, versions: [], current_version: 1 } }), /Structure awaiting import/);
});

test("atom distance and angle use actual coordinates", () => {
  const atoms = [{ element: "C", x: 1, y: 0, z: 0 }, { element: "C", x: 0, y: 0, z: 0 }, { element: "O", x: 0, y: 1, z: 0 }];
  assert.deepEqual(measurement(atoms.slice(0, 2)), { value: 1, unit: "Å" });
  assert.deepEqual(measurement(atoms), { value: 90, unit: "°" });
  assert.equal(measurement([atoms[0], atoms[0], atoms[2]]), null);
});

test("voice interprets navigation and important actions before execution", () => {
  assert.deepEqual(interpretVoice("Open molecule MLX-042."), { type: "navigate", href: "/molecules/MLX-042", interpretation: "Open molecule MLX-042" });
  assert.equal(interpretVoice("Run solubility analysis.").type, "solubility");
  assert.equal(interpretVoice("Add this molecule to review.").type, "review");
});

test("voice cannot approve a laboratory experiment", () => {
  assert.equal(interpretVoice("Approve the laboratory experiment").type, "unsupported");
  assert.equal(interpretVoice("Approve experiment EXP-001").type, "unsupported");
});

test("client schemas reject missing credentials and structures", () => {
  assert.equal(loginSchema.safeParse({ email: "invalid", password: "" }).success, false);
  assert.equal(moleculeSchema.safeParse({ name: "Molecule", smiles: "", source_url: "source" }).success, false);
});

test("scientific record display escapes user content", () => {
  const markup = render(DataPair, { label: "Source", value: "<script>alert('x')</script>" });
  assert.ok(markup.includes("&lt;script&gt;"));
  assert.ok(!markup.includes("<script>"));
});
