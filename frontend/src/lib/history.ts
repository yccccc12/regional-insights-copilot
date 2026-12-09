import type { HistoryTurn } from "@/lib/types";

// Must match the server limits (MAX_HISTORY_TURNS and HistoryTurn in backend/app/agent.py).
export const MAX_HISTORY_TURNS = 6;
const MAX_ANSWER_CHARS = 4000;

type PastTurn = { question: string; status: string; result?: { answer: string } };

/** The last few answered turns, in order. Failed or unfinished turns are left out. */
export function buildHistory(turns: PastTurn[]): HistoryTurn[] {
  return turns
    .filter((turn) => turn.status === "done" && turn.result)
    .slice(-MAX_HISTORY_TURNS)
    .map((turn) => ({
      question: turn.question,
      answer: (turn.result?.answer ?? "").slice(0, MAX_ANSWER_CHARS),
    }));
}
