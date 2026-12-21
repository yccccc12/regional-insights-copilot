"use client";

import { ThumbsDown, ThumbsUp } from "lucide-react";
import { type FormEvent, useState } from "react";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import type { FeedbackRating } from "@/lib/types";

type Props = { onSend: (rating: FeedbackRating, comment: string) => Promise<void> };

/** Thumbs up or down under an answer. A thumbs down offers an optional comment. */
export function FeedbackBar({ onSend }: Props) {
  const [step, setStep] = useState<"asking" | "commenting" | "sent">("asking");
  const [comment, setComment] = useState("");
  const [sending, setSending] = useState(false);
  const [failed, setFailed] = useState(false);

  async function submit(rating: FeedbackRating, text: string) {
    setSending(true);
    setFailed(false);
    try {
      await onSend(rating, text);
      setStep("sent");
    } catch {
      setFailed(true);
    } finally {
      setSending(false);
    }
  }

  function submitComment(event: FormEvent) {
    event.preventDefault();
    void submit("down", comment.trim());
  }

  if (step === "sent") {
    return (
      <p role="status" className="mt-4 text-sm text-muted-foreground">
        Thanks for the feedback.
      </p>
    );
  }

  return (
    <div className="mt-4 text-sm">
      {step === "asking" ? (
        <div className="flex items-center gap-1">
          <span className="mr-1 text-muted-foreground">Was this helpful?</span>
          <Button variant="ghost" size="icon-sm" aria-label="Helpful" disabled={sending} onClick={() => void submit("up", "")}>
            <ThumbsUp />
          </Button>
          <Button variant="ghost" size="icon-sm" aria-label="Not helpful" disabled={sending} onClick={() => setStep("commenting")}>
            <ThumbsDown />
          </Button>
        </div>
      ) : (
        <form onSubmit={submitComment} className="flex flex-wrap items-center gap-2">
          <Input
            value={comment}
            onChange={(event) => setComment(event.target.value)}
            maxLength={500}
            placeholder="What was wrong? (optional)"
            aria-label="What was wrong?"
            className="min-w-48 flex-1"
            disabled={sending}
          />
          <Button type="submit" size="sm" disabled={sending}>
            Send
          </Button>
          <Button type="button" variant="ghost" size="sm" disabled={sending} onClick={() => setStep("asking")}>
            Cancel
          </Button>
        </form>
      )}
      {failed && (
        <p role="alert" className="mt-2 text-red-ink">
          Couldn&apos;t send your feedback. Try again.
        </p>
      )}
    </div>
  );
}
