export type ChartType = "line" | "bar" | "pie";

export type ChartValue = string | number | null;

export type ChartSpec = {
  chart_type: ChartType;
  title: string;
  x: string;
  y: string;
  series: string | null;
  data: Record<string, ChartValue>[];
};

export type Source = {
  purpose: string;
  sql: string;
};

/** What POST /chat returns. */
export type AgentResult = {
  answer: string;
  sources: Source[];
  charts: ChartSpec[];
  figures_removed: number;
};

/** One line of the POST /chat/stream response. */
export type StreamEvent =
  | { type: "step"; text: string }
  | { type: "result"; result: AgentResult }
  | { type: "error"; message: string };

/** What GET /me returns. */
export type Me = {
  role: string;
  region_id: number | null;
  region_name: string | null;
};
