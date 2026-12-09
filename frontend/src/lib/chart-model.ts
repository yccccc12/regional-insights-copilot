import type { ChartSpec, ChartValue } from "@/lib/types";

// Cola red first, then colours that stay distinguishable in light and in print.
const SERIES_COLORS = [
  "var(--chart-1)",
  "var(--chart-2)",
  "var(--chart-3)",
  "var(--chart-4)",
  "var(--chart-5)",
  "var(--chart-6)",
];

export type ChartSeries = { key: string; label: string; color: string };
export type ChartRow = Record<string, string | number | null>;
export type ChartModel = { rows: ChartRow[]; series: ChartSeries[] };

const ISO_DATE = /^(\d{4})-(\d{2})-(\d{2})$/;
const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];

/** "2026-09-01" becomes "Sep 2026"; anything else is shown as it is. */
export function formatXLabel(value: string | number): string {
  const match = ISO_DATE.exec(String(value));
  if (!match) return String(value);
  return `${MONTHS[Number(match[2]) - 1]} ${match[1]}`;
}

export function formatCompact(value: number): string {
  return new Intl.NumberFormat("en-US", { notation: "compact", maximumFractionDigits: 1 }).format(value);
}

/** "out_of_stock_rate" becomes "Out of stock rate". */
export function labelFor(column: string): string {
  const spaced = column.replaceAll("_", " ");
  return spaced.charAt(0).toUpperCase() + spaced.slice(1);
}

function toNumber(value: ChartValue | undefined): number | null {
  if (typeof value === "number") return value;
  if (typeof value === "string" && value.trim() !== "" && !Number.isNaN(Number(value))) {
    return Number(value);
  }
  return null;
}

export type PieSlice = { key: string; label: string; value: number; fill: string };

/** One slice per row. Keys are positional for the same reason as in buildChartModel. */
export function buildPieModel(chart: ChartSpec): PieSlice[] {
  return chart.data.map((row, index) => {
    const color = SERIES_COLORS[index % SERIES_COLORS.length];
    return {
      key: `s${index}`,
      label: formatXLabel(String(row[chart.x])),
      value: toNumber(row[chart.y]) ?? 0,
      fill: color,
    };
  });
}

/**
 * Rows and series ready for Recharts. Series keys are positional (s0, s1, ...) because
 * product or channel names can contain characters that are not valid in a CSS variable.
 */
export function buildChartModel(chart: ChartSpec): ChartModel {
  if (!chart.series) {
    return {
      rows: chart.data.map((row) => ({ x: String(row[chart.x]), s0: toNumber(row[chart.y]) })),
      series: [{ key: "s0", label: labelFor(chart.y), color: SERIES_COLORS[0] }],
    };
  }

  const labels: string[] = [];
  const rowsByX = new Map<string, ChartRow>();

  for (const row of chart.data) {
    const label = String(row[chart.series]);
    let index = labels.indexOf(label);
    if (index === -1) {
      labels.push(label);
      index = labels.length - 1;
    }
    const x = String(row[chart.x]);
    const entry = rowsByX.get(x) ?? { x };
    entry[`s${index}`] = toNumber(row[chart.y]);
    rowsByX.set(x, entry);
  }

  return {
    rows: [...rowsByX.values()],
    series: labels.map((label, index) => ({
      key: `s${index}`,
      label,
      color: SERIES_COLORS[index % SERIES_COLORS.length],
    })),
  };
}
