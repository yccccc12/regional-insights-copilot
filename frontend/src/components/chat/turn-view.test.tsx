import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import { TurnView } from "@/components/chat/turn-view";

describe("TurnView", () => {
  it("shows a starting message before the first step arrives", () => {
    render(<TurnView turn={{ id: 1, question: "Q?", status: "loading", steps: [] }} />);

    expect(screen.getByText("Getting started")).toBeInTheDocument();
  });

  it("lists the agent's steps while it works", () => {
    render(
      <TurnView
        turn={{
          id: 1,
          question: "Q?",
          status: "loading",
          steps: ["Reading your question", "Querying the data: Sprite units"],
        }}
      />,
    );

    expect(screen.getByText("Reading your question")).toBeInTheDocument();
    expect(screen.getByText("Querying the data: Sprite units")).toBeInTheDocument();
    expect(screen.queryByText("Getting started")).not.toBeInTheDocument();
  });

  it("shows the error as an alert", () => {
    render(<TurnView turn={{ id: 1, question: "Q?", status: "error", steps: [], error: "Try again in a minute." }} />);

    expect(screen.getByRole("alert")).toHaveTextContent("Try again in a minute.");
  });

  it("links each citation to its numbered source", () => {
    render(
      <TurnView
        turn={{
          id: 1,
          question: "Q?",
          status: "done",
          steps: [],
          result: {
            answer: "**Observations**\n- North sold 38,482 units. [1]",
            sources: [{ purpose: "Q3 units", sql: "SELECT 1" }],
            charts: [],
            figures_removed: 0,
            trace_id: null,
          },
        }}
      />,
    );

    expect(screen.getByRole("link", { name: "Source 1" })).toHaveAttribute("href", "#source-1");
    expect(screen.getByText("Q3 units").closest("li")).toHaveAttribute("id", "source-1");
  });

  it("shows the answer, flags unverified figures and lists the sources", () => {
    render(
      <TurnView
        turn={{
          id: 1,
          question: "Q?",
          status: "done",
          steps: ["Reading your question", "Checking the figures against the data"],
          result: {
            answer: "**Observations**\n- North sold 38,482 units [unverified]",
            sources: [{ purpose: "Q3 units", sql: "SELECT 1" }],
            charts: [],
            figures_removed: 0,
            trace_id: null,
          },
        }}
      />,
    );

    expect(screen.getByRole("heading", { name: "Observations" })).toBeInTheDocument();
    expect(screen.getByText("unverified")).toBeInTheDocument();
    expect(screen.getByText("Q3 units")).toBeInTheDocument();
    expect(screen.getByText(/How this was worked out \(2 steps\)/)).toBeInTheDocument();
  });

  describe("feedback buttons", () => {
    const answered = (trace_id: string | null) => ({
      id: 1,
      question: "Q?",
      status: "done" as const,
      steps: [],
      result: { answer: "**Observations**\n- Fine.", sources: [], charts: [], figures_removed: 0, trace_id },
    });

    it("are shown when the answer has a trace id", () => {
      render(<TurnView turn={answered("a".repeat(32))} onFeedback={vi.fn()} />);

      expect(screen.getByRole("button", { name: "Helpful" })).toBeInTheDocument();
      expect(screen.getByRole("button", { name: "Not helpful" })).toBeInTheDocument();
    });

    it("are hidden when tracing is off", () => {
      render(<TurnView turn={answered(null)} onFeedback={vi.fn()} />);

      expect(screen.queryByRole("button", { name: "Helpful" })).not.toBeInTheDocument();
    });

    it("send the trace id of their own answer", async () => {
      const onFeedback = vi.fn().mockResolvedValue(undefined);
      render(<TurnView turn={answered("b".repeat(32))} onFeedback={onFeedback} />);

      await userEvent.click(screen.getByRole("button", { name: "Helpful" }));

      expect(onFeedback).toHaveBeenCalledWith("b".repeat(32), "up", "");
    });
  });
});
