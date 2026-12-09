import { describe, expect, it } from "vitest";

import { buildChartModel, buildPieModel, formatXLabel, labelFor } from "@/lib/chart-model";
import type { ChartSpec } from "@/lib/types";

const base: ChartSpec = { chart_type: "line", title: "t", x: "month", y: "units", series: null, data: [] };

describe("buildChartModel", () => {
  it("builds one series when there is no series column", () => {
    const model = buildChartModel({
      ...base,
      data: [
        { month: "2026-08-01", units: 8000 },
        { month: "2026-09-01", units: 6500 },
      ],
    });

    expect(model.series).toHaveLength(1);
    expect(model.rows).toEqual([
      { x: "2026-08-01", s0: 8000 },
      { x: "2026-09-01", s0: 6500 },
    ]);
  });

  it("pivots a series column into one series per value", () => {
    const model = buildChartModel({
      ...base,
      series: "brand",
      data: [
        { month: "2026-08-01", brand: "Pepsi", units: 8000 },
        { month: "2026-08-01", brand: "Coke", units: 9000 },
        { month: "2026-09-01", brand: "Pepsi", units: 6500 },
      ],
    });

    expect(model.series.map((entry) => entry.label)).toEqual(["Pepsi", "Coke"]);
    expect(model.rows).toEqual([
      { x: "2026-08-01", s0: 8000, s1: 9000 },
      { x: "2026-09-01", s0: 6500 },
    ]);
  });

  it("uses null for values that are not numbers", () => {
    const model = buildChartModel({ ...base, data: [{ month: "2026-08-01", units: null }] });

    expect(model.rows[0].s0).toBeNull();
  });
});

describe("buildPieModel", () => {
  const pie: ChartSpec = { ...base, chart_type: "pie", x: "channel", data: [] };

  it("makes one slice per row with its own colour", () => {
    const slices = buildPieModel({
      ...pie,
      data: [
        { channel: "supermarket", units: 6071 },
        { channel: "online", units: "2035" },
      ],
    });

    expect(slices.map((slice) => [slice.label, slice.value])).toEqual([
      ["supermarket", 6071],
      ["online", 2035],
    ]);
    expect(slices[0].fill).not.toBe(slices[1].fill);
  });

  it("treats a value that is not a number as zero", () => {
    expect(buildPieModel({ ...pie, data: [{ channel: "online", units: null }] })[0].value).toBe(0);
  });
});

describe("labels", () => {
  it("formats ISO dates as month and year", () => {
    expect(formatXLabel("2026-09-01")).toBe("Sep 2026");
  });

  it("leaves other labels alone", () => {
    expect(formatXLabel("Supermarket")).toBe("Supermarket");
  });

  it("makes column names readable", () => {
    expect(labelFor("out_of_stock_rate")).toBe("Out of stock rate");
  });
});
