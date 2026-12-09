import { describe, expect, it } from "vitest";

import { buildHistory, MAX_HISTORY_TURNS } from "@/lib/history";

const done = (question: string, answer = "A") => ({ question, status: "done", result: { answer } });

describe("buildHistory", () => {
  it("keeps answered turns in order", () => {
    expect(buildHistory([done("one"), done("two", "B")])).toEqual([
      { question: "one", answer: "A" },
      { question: "two", answer: "B" },
    ]);
  });

  it("leaves out failed and unfinished turns", () => {
    const history = buildHistory([
      done("one"),
      { question: "broken", status: "error" },
      { question: "waiting", status: "loading" },
    ]);

    expect(history.map((turn) => turn.question)).toEqual(["one"]);
  });

  it("sends only the most recent turns", () => {
    const turns = Array.from({ length: MAX_HISTORY_TURNS + 2 }, (_, index) => done(`q${index}`));

    const history = buildHistory(turns);

    expect(history).toHaveLength(MAX_HISTORY_TURNS);
    expect(history[0].question).toBe("q2");
  });

  it("shortens a very long answer so the server accepts it", () => {
    expect(buildHistory([done("one", "x".repeat(5000))])[0].answer).toHaveLength(4000);
  });
});
