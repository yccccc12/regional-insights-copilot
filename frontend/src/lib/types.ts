export type ChartType = "line" | "bar";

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

/** What GET /me returns. */
export type Me = {
  role: string;
  region_id: number | null;
  region_name: string | null;
};
