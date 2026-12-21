import { afterEach, describe, expect, it, vi } from "vitest";

import { ApiError, askQuestion, sendFeedback } from "@/lib/api";

function streamOf(...chunks: string[]): Response {
  const encoder = new TextEncoder();
  const body = new ReadableStream<Uint8Array>({
    start(controller) {
      for (const chunk of chunks) controller.enqueue(encoder.encode(chunk));
      controller.close();
    },
  });
  return new Response(body, { status: 200 });
}

const RESULT = { answer: "A", sources: [], charts: [], figures_removed: 0, trace_id: null };

afterEach(() => vi.unstubAllGlobals());

describe("askQuestion", () => {
  it("reports each step and returns the result, even when lines are split across chunks", async () => {
    const lines = [
      JSON.stringify({ type: "step", text: "Reading your question" }),
      JSON.stringify({ type: "step", text: "Querying the data: units" }),
      JSON.stringify({ type: "result", result: RESULT }),
    ].join("\n");
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(streamOf(lines.slice(0, 40), lines.slice(40) + "\n")));
    const steps: string[] = [];

    const result = await askQuestion("token", "Q?", [], (text) => steps.push(text));

    expect(steps).toEqual(["Reading your question", "Querying the data: units"]);
    expect(result).toEqual(RESULT);
  });

  it("sends the earlier turns with the question", async () => {
    const line = JSON.stringify({ type: "result", result: RESULT });
    const fetchMock = vi.fn().mockResolvedValue(streamOf(line + "\n"));
    vi.stubGlobal("fetch", fetchMock);
    const history = [{ question: "How did Pepsi do?", answer: "Pepsi sold 6,500 units." }];

    await askQuestion("token", "And August?", history, () => {});

    const init = fetchMock.mock.calls[0][1] as RequestInit;
    expect(JSON.parse(init.body as string)).toEqual({ question: "And August?", history });
  });

  it("throws the server's message for an error event", async () => {
    const line = JSON.stringify({ type: "error", message: "Something went wrong on our side. Try again." });
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(streamOf(line + "\n")));

    await expect(askQuestion("token", "Q?", [], () => {})).rejects.toThrow("Something went wrong on our side.");
  });

  it("explains an interrupted stream that never produced an answer", async () => {
    const line = JSON.stringify({ type: "step", text: "Reading your question" });
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(streamOf(line + "\n")));

    await expect(askQuestion("token", "Q?", [], () => {})).rejects.toThrow(/interrupted/);
  });

  it("maps an HTTP failure to plain language", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(new Response("{}", { status: 429 })));

    const failure = await askQuestion("token", "Q?", [], () => {}).catch((error: unknown) => error);

    expect(failure).toBeInstanceOf(ApiError);
    expect((failure as ApiError).status).toBe(429);
    expect((failure as ApiError).message).toMatch(/Try again in a minute/);
  });
});

describe("sendFeedback", () => {
  it("posts the rating and comment with the trace id", async () => {
    const fetchMock = vi.fn().mockResolvedValue(new Response(null, { status: 204 }));
    vi.stubGlobal("fetch", fetchMock);

    await sendFeedback("token", "a".repeat(32), "down", "Wrong product");

    const [url, init] = fetchMock.mock.calls[0] as [string, RequestInit];
    expect(url).toMatch(/\/feedback$/);
    expect(init.method).toBe("POST");
    expect(JSON.parse(init.body as string)).toEqual({ trace_id: "a".repeat(32), rating: "down", comment: "Wrong product" });
  });

  it("maps an HTTP failure to plain language", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(new Response("{}", { status: 429 })));

    await expect(sendFeedback("token", "a".repeat(32), "up", "")).rejects.toThrow(/Try again in a minute/);
  });
});
