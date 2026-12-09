import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { TurnView } from "@/components/chat/turn-view";

describe("TurnView", () => {
  it("shows a loading message while waiting", () => {
    render(<TurnView turn={{ id: 1, question: "Q?", status: "loading" }} />);

    expect(screen.getByText(/Checking your region/)).toBeInTheDocument();
  });

  it("shows the error as an alert", () => {
    render(<TurnView turn={{ id: 1, question: "Q?", status: "error", error: "Try again in a minute." }} />);

    expect(screen.getByRole("alert")).toHaveTextContent("Try again in a minute.");
  });

  it("shows the answer, flags unverified figures and lists the sources", () => {
    render(
      <TurnView
        turn={{
          id: 1,
          question: "Q?",
          status: "done",
          result: {
            answer: "**Observations**\n- North sold 38,482 units [unverified]",
            sources: [{ purpose: "Q3 units", sql: "SELECT 1" }],
            charts: [],
            figures_removed: 0,
          },
        }}
      />,
    );

    expect(screen.getByRole("heading", { name: "Observations" })).toBeInTheDocument();
    expect(screen.getByText("unverified")).toBeInTheDocument();
    expect(screen.getByText("Q3 units")).toBeInTheDocument();
  });
});
