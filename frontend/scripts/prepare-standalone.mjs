import { cp, mkdir } from "node:fs/promises";
import path from "node:path";

const destination = path.resolve(".next/standalone");
const buildRoot = path.resolve(".next");
if (!destination.startsWith(buildRoot + path.sep)) throw new Error("Standalone output must stay inside the build directory.");
await mkdir(path.join(destination, ".next"), { recursive: true });
await cp(".next/static", path.join(destination, ".next/static"), { recursive: true });
await cp("public", path.join(destination, "public"), { recursive: true });
console.log("Standalone server includes public assets and compiled static files.");
