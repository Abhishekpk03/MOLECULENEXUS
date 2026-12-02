import { createRequire } from "node:module";
const require = createRequire(import.meta.url);
const packages = ["@tanstack/react-query", "zustand", "react-hook-form", "@hookform/resolvers/zod", "framer-motion", "@radix-ui/react-dialog", "3dmol", "@rdkit/rdkit", "smiles-drawer", "@xyflow/react", "echarts", "@fontsource-variable/space-grotesk", "@fontsource-variable/inter", "@fontsource/ibm-plex-mono"];
const unavailable = packages.filter(packageName => { try { require.resolve(packageName); return false; } catch { return true; } });
if (unavailable.length) throw new Error(`Install the connected-build dependencies before deployment. Missing ${unavailable.join(", ")}.`);
console.log("All connected-build packages resolved.");
