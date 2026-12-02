"use client";
import { ReactNode, useEffect, useRef } from "react";
import { QueryClient, QueryClientProvider, useQuery } from "@tanstack/react-query";
import { create } from "zustand";
import { persist } from "zustand/middleware";
import { motion, useReducedMotion } from "framer-motion";
import { Background, Controls, Handle, Position, ReactFlow } from "@xyflow/react";
import * as echarts from "echarts";
import "@xyflow/react/dist/style.css";
import { api } from "@/lib/api";
import type { RoutingDecision, ScientificPoint } from "@/lib/types";
export { PlatformDialog, FormController } from "./primitives";
const client = new QueryClient({
  defaultOptions: {
    queries: {
      staleTime: 15000, retry: 1, refetchOnWindowFocus: true
    }
  }
});
const useStore = create(persist<{
  projectId: string;
  comparison: string[];
  setProjectId: (id: string) => void;
  toggleComparison: (id: string) => void;
  clearComparison: () => void;
}>(set => ({
  projectId: "", comparison: [], setProjectId: projectId => set({ projectId }),
  toggleComparison: id => set(state => ({ comparison: state.comparison.includes(id) ? state.comparison.filter(value => value !== id) : [...state.comparison, id].slice(-3) })),
  clearComparison: () => set({ comparison: [] }),
}), { name: "nexus-workspace" }));
export function PlatformProvider({ children }: {
  children: ReactNode;
}) {
  return <QueryClientProvider client={client}>

    {children}

  </QueryClientProvider>;
}
export function useWorkspace() { return useStore(); }
export function useResource<T>(key: string, options: {
  enabled?: boolean;
  pollInterval?: number;
} = {}) {
  const query = useQuery({
    queryKey: [key], queryFn: () => api<T>(key), enabled: options.enabled !== false, refetchInterval: options.pollInterval, retry: (count, error) => count < 1 && !("status" in error && error.status === 401)
  });
  return {
    data: query.data, loading: query.isPending && options.enabled !== false, error: query.error, lastUpdated: query.dataUpdatedAt, refetch: query.refetch
  };
}
export function invalidate(prefix = "") { void client.invalidateQueries({ predicate: query => String(query.queryKey[0]).startsWith(prefix) }); }
export function clearCache() { client.clear(); }
export function MotionPanel({ children, className = "" }: {
  children: ReactNode;
  className?: string;
}) {
  const reduce = useReducedMotion();
  return <motion.div className={className} initial={reduce ? false : { opacity: 0, y: 6 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: .2 }}>

    {children}

  </motion.div>;
}
function RoutingNode({ data }: {
  data: {
    title: string;
    description: string;
    tone?: string;
  };
}) {
  return <div className={`flow-node ${data.tone || ""}`}>

    <Handle type="target" position={Position.Left} />

    <span>

      {data.description}

    </span>

    <strong>

      {data.title}

    </strong>

    <Handle type="source" position={Position.Right} />

  </div>;
}
const nodeTypes = { science: RoutingNode };
export function FlowCanvas({ decision }: {
  decision: RoutingDecision | undefined;
}) {
  const candidates = decision?.evidence.candidates || [];
  const nodes = [
    {
      id: "molecule", type: "science", position: { x: 0, y: 90 }, data: {
        title: "Molecule input", description: "Versioned structure", tone: "input"
      }
    },
    {
      id: "target", type: "science", position: { x: 0, y: 240 }, data: {
        title: decision?.evidence.target?.symbol || "Target input", description: "Target context", tone: "input"
      }
    },
    {
      id: "profile", type: "science", position: { x: 240, y: 165 }, data: { title: "Molecular profiling", description: "Descriptors & domain" }
    },
    ...candidates.map((candidate, index) => ({
      id: candidate.model_version_id, type: "science", position: { x: 500, y: index * 150 }, data: {
        title: candidate.name, description: candidate.compatible ? "Eligible model" : candidate.reasons[0], tone: candidate.compatible ? "eligible" : "unavailable"
      }
    })),
    {
      id: "reliability", type: "science", position: { x: 760, y: 90 }, data: { title: "Reliability evidence", description: "Uncertainty · calibration · OOD" }
    },
    {
      id: "selected", type: "science", position: { x: 1000, y: 160 }, data: {
        title: decision?.evidence.selected?.name || "No eligible model", description: "Persisted routing decision", tone: "selected"
      }
    },
    {
      id: "recommendation", type: "science", position: { x: 1240, y: 160 }, data: { title: "Human-guided next action", description: decision?.evidence.selected ? "Evaluate selected model" : "Connect validated evidence" }
    },
  ];
  const pairs = [["molecule", "profile"], ["target", "profile"], ...candidates.flatMap(candidate => [["profile", candidate.model_version_id], [candidate.model_version_id, "reliability"]]), ["reliability", "selected"], ["selected", "recommendation"]];
  return <div className="flow-canvas">

    <ReactFlow nodes={nodes} edges={pairs.map(([source, target]) => ({
      id: `${source}-${target}`, source, target, style: { stroke: "#7C5CFF" }
    }))} nodeTypes={nodeTypes} fitView nodesDraggable nodesConnectable={false} colorMode="dark" aria-label="Interactive adaptive model routing graph">

      <Background color="#414958" gap={28} />

      <Controls />

    </ReactFlow>

  </div>;
}
export function ScientificChart({ points, xKey, yKey, xLabel, yLabel, onSelect }: {
  points: ScientificPoint[];
  xKey: string;
  yKey: string;
  xLabel: string;
  yLabel: string;
  onSelect?: (id: string) => void;
}) {
  const element = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (!element.current)
      return;
    const plot = echarts.init(element.current, undefined, { renderer: "canvas" });
    const rows = points.filter(point => typeof point[xKey] === "number" && typeof point[yKey] === "number");
    plot.setOption({
      backgroundColor: "transparent", textStyle: { color: "#8E9AAC", fontFamily: "Inter" }, aria: { enabled: true }, tooltip: {
        renderMode: "richText", trigger: "item", formatter: (value: {
          data: {
            name: string;
            value: number[];
          };
        }) => `${value.data.name}\n${xLabel} ${value.data.value[0]}\n${yLabel} ${value.data.value[1]}`
      }, xAxis: {
        type: "value", name: xLabel, nameLocation: "middle", nameGap: 32, splitLine: { lineStyle: { color: "#2b3342" } }
      }, yAxis: {
        type: "value", name: yLabel, splitLine: { lineStyle: { color: "#2b3342" } }
      }, grid: {
        left: 65, right: 25, top: 40, bottom: 65
      }, series: [{
        type: "scatter", symbolSize: 12, itemStyle: { color: "#B89CFF" }, data: rows.map(point => ({
          name: point.name, id: point.id, value: [point[xKey], point[yKey]]
        }))
      }]
    });
    plot.on("click", ({ data }) => {
      if (data && typeof data === "object" && "id" in data && typeof data.id === "string")
        onSelect?.(data.id);
    });
    const observer = new ResizeObserver(() => plot.resize());
    observer.observe(element.current);
    return () => { observer.disconnect(); plot.dispose(); };
  }, [points, xKey, yKey, xLabel, yLabel, onSelect]);
  if (!points.some(point => typeof point[xKey] === "number" && typeof point[yKey] === "number"))
    return <div className="chart-empty">

      <p>

        {"Comparable numeric evidence is required for this plot."}

      </p>

      <span>

        {xLabel}

        {" and "}

        {yLabel}

        {" are currently unavailable."}

      </span>

    </div>;
  return <div ref={element} className="echarts-science" role="img" aria-label={`${xLabel} against ${yLabel}`} />;
}
