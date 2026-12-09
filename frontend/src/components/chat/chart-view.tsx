"use client";

import { Bar, BarChart, CartesianGrid, Line, LineChart, Pie, PieChart, XAxis, YAxis } from "recharts";

import {
  type ChartConfig,
  ChartContainer,
  ChartLegend,
  ChartLegendContent,
  ChartTooltip,
  ChartTooltipContent,
} from "@/components/ui/chart";
import { buildChartModel, buildPieModel, formatCompact, formatXLabel } from "@/lib/chart-model";
import type { ChartSpec } from "@/lib/types";

export function ChartView({ chart }: { chart: ChartSpec }) {
  if (chart.chart_type === "pie") return <PieView chart={chart} />;
  return <CartesianView chart={chart} />;
}

function PieView({ chart }: { chart: ChartSpec }) {
  const slices = buildPieModel(chart);
  const config: ChartConfig = Object.fromEntries(
    slices.map((slice) => [slice.key, { label: slice.label, color: slice.fill }]),
  );

  return (
    <figure className="mt-8">
      <figcaption className="mb-3 font-heading text-base font-semibold">{chart.title}</figcaption>
      <ChartContainer config={config} className="aspect-auto h-64 w-full">
        <PieChart>
          <ChartTooltip content={<ChartTooltipContent nameKey="key" hideLabel />} />
          <Pie data={slices} dataKey="value" nameKey="key" outerRadius="80%" />
          <ChartLegend content={<ChartLegendContent nameKey="key" />} />
        </PieChart>
      </ChartContainer>
    </figure>
  );
}

function CartesianView({ chart }: { chart: ChartSpec }) {
  const { rows, series } = buildChartModel(chart);
  const config: ChartConfig = Object.fromEntries(
    series.map((entry) => [entry.key, { label: entry.label, color: entry.color }]),
  );
  const showLegend = series.length > 1;

  const axes = (
    <>
      <CartesianGrid vertical={false} stroke="var(--border)" />
      <XAxis dataKey="x" tickLine={false} axisLine={false} tickMargin={8} tickFormatter={(value: string) => formatXLabel(value)} minTickGap={24} />
      <YAxis tickLine={false} axisLine={false} width={48} tickFormatter={formatCompact} />
      <ChartTooltip content={<ChartTooltipContent labelFormatter={(label) => formatXLabel(String(label))} />} />
      {showLegend && <ChartLegend content={<ChartLegendContent />} />}
    </>
  );

  return (
    <figure className="mt-8">
      <figcaption className="mb-3 font-heading text-base font-semibold">{chart.title}</figcaption>
      <ChartContainer config={config} className="aspect-auto h-64 w-full">
        {chart.chart_type === "line" ? (
          <LineChart data={rows} margin={{ left: 0, right: 8, top: 8 }}>
            {axes}
            {series.map((entry) => (
              <Line
                key={entry.key}
                dataKey={entry.key}
                stroke={`var(--color-${entry.key})`}
                strokeWidth={2.5}
                dot={rows.length <= 12}
                connectNulls
              />
            ))}
          </LineChart>
        ) : (
          <BarChart data={rows} margin={{ left: 0, right: 8, top: 8 }}>
            {axes}
            {series.map((entry) => (
              <Bar key={entry.key} dataKey={entry.key} fill={`var(--color-${entry.key})`} radius={[3, 3, 0, 0]} />
            ))}
          </BarChart>
        )}
      </ChartContainer>
    </figure>
  );
}
