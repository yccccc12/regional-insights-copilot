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
  /** Sent back with feedback so it can be linked to the answer's trace. Null when tracing is off. */
  trace_id: string | null;
};

export type FeedbackRating = "up" | "down";

/** An earlier question and the answer shown for it, sent back so follow-ups make sense. */
export type HistoryTurn = { question: string; answer: string };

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
