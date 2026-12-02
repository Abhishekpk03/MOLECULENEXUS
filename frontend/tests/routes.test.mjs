import test from "node:test";
import assert from "node:assert/strict";
import { access, readFile } from "node:fs/promises";
import path from "node:path";

const routes = ["login", "dashboard", "projects", "projects/[projectId]", "discovery", "datasets", "assistant", "targets", "targets/[targetId]", "molecules", "molecules/[moleculeId]", "design-studio", "model-observatory", "model-router", "analysis", "virtual-chemistry", "candidates", "experiments", "active-learning", "feedback", "reports", "governance", "settings"];
for (const route of routes) test(`App Router entry point /${route}`, async () => {
  const filename = path.resolve("src/app", route === "login" ? route : `(workspace)/${route}`, "page.tsx");
  await access(filename);
  const source = await readFile(filename, "utf8");
  assert.match(source, /export default/);
});
