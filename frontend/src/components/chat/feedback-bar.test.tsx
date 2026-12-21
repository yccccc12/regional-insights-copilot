import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import { FeedbackBar } from "@/components/chat/feedback-bar";

describe("FeedbackBar", () => {
  it("sends a thumbs up at once and says thanks", async () => {
    const onSend = vi.fn().mockResolvedValue(undefined);
    render(<FeedbackBar onSend={onSend} />);

    await userEvent.click(screen.getByRole("button", { name: "Helpful" }));

    expect(onSend).toHaveBeenCalledWith("up", "");
    expect(await screen.findByRole("status")).toHaveTextContent("Thanks for the feedback.");
  });

  it("asks what was wrong after a thumbs down and sends the comment", async () => {
    const onSend = vi.fn().mockResolvedValue(undefined);
    render(<FeedbackBar onSend={onSend} />);

    await userEvent.click(screen.getByRole("button", { name: "Not helpful" }));
    expect(onSend).not.toHaveBeenCalled();
    await userEvent.type(screen.getByLabelText("What was wrong?"), "  Wrong product ");
    await userEvent.click(screen.getByRole("button", { name: "Send" }));

    expect(onSend).toHaveBeenCalledWith("down", "Wrong product");
    expect(await screen.findByRole("status")).toBeInTheDocument();
  });

  it("lets the manager send a thumbs down without a comment", async () => {
    const onSend = vi.fn().mockResolvedValue(undefined);
    render(<FeedbackBar onSend={onSend} />);

    await userEvent.click(screen.getByRole("button", { name: "Not helpful" }));
    await userEvent.click(screen.getByRole("button", { name: "Send" }));

    expect(onSend).toHaveBeenCalledWith("down", "");
  });

  it("goes back to the question when the comment box is cancelled", async () => {
    const onSend = vi.fn();
    render(<FeedbackBar onSend={onSend} />);

    await userEvent.click(screen.getByRole("button", { name: "Not helpful" }));
    await userEvent.click(screen.getByRole("button", { name: "Cancel" }));

    expect(screen.getByRole("button", { name: "Helpful" })).toBeInTheDocument();
    expect(onSend).not.toHaveBeenCalled();
  });

  it("shows an error and keeps the buttons so the manager can try again", async () => {
    const onSend = vi.fn().mockRejectedValueOnce(new Error("down")).mockResolvedValueOnce(undefined);
    render(<FeedbackBar onSend={onSend} />);

    await userEvent.click(screen.getByRole("button", { name: "Helpful" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Couldn't send your feedback");

    await userEvent.click(screen.getByRole("button", { name: "Helpful" }));
    expect(await screen.findByRole("status")).toBeInTheDocument();
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
  });
});
