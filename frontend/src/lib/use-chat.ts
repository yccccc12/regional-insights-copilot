"use client";

import { useCallback, useState } from "react";

import { ApiError, askQuestion, sendFeedback } from "@/lib/api";
import { buildHistory } from "@/lib/history";
import type { AgentResult, FeedbackRating } from "@/lib/types";

export type Turn = {
  id: number;
  question: string;
  status: "loading" | "done" | "error";
  steps: string[];
  result?: AgentResult;
  error?: string;
};

type Options = {
  getToken: () => Promise<string | null>;
  onSessionExpired: () => void;
};

export function useChat({ getToken, onSessionExpired }: Options) {
  const [turns, setTurns] = useState<Turn[]>([]);
  const busy = turns.some((turn) => turn.status === "loading");

  const ask = useCallback(
    async (question: string) => {
      const id = Date.now();
      const update = (patch: Partial<Turn>) =>
        setTurns((current) => current.map((turn) => (turn.id === id ? { ...turn, ...patch } : turn)));

      const addStep = (text: string) =>
        setTurns((current) =>
          current.map((turn) => (turn.id === id ? { ...turn, steps: [...turn.steps, text] } : turn)),
        );

      const history = buildHistory(turns);
      setTurns((current) => [...current, { id, question, status: "loading", steps: [] }]);

      try {
        const token = await getToken();
        if (!token) {
          onSessionExpired();
          return;
        }
        update({ status: "done", result: await askQuestion(token, question, history, addStep) });
      } catch (error) {
        if (error instanceof ApiError && error.status === 401) onSessionExpired();
        const message = error instanceof ApiError ? error.message : "Something went wrong. Try again.";
        update({ status: "error", error: message });
      }
    },
    [turns, getToken, onSessionExpired],
  );

  const giveFeedback = useCallback(
    async (traceId: string, rating: FeedbackRating, comment: string) => {
      const token = await getToken();
      if (!token) {
        onSessionExpired();
        return;
      }
      try {
        await sendFeedback(token, traceId, rating, comment);
      } catch (error) {
        if (error instanceof ApiError && error.status === 401) onSessionExpired();
        throw error;
      }
    },
    [getToken, onSessionExpired],
  );

  const reset = useCallback(() => setTurns([]), []);

  return { turns, busy, ask, giveFeedback, reset };
}
