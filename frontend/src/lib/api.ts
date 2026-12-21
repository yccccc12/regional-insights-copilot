import type { AgentResult, FeedbackRating, HistoryTurn, Me, StreamEvent } from "@/lib/types";

const API_URL = process.env.NEXT_PUBLIC_API_URL ?? "http://127.0.0.1:8000";

export class ApiError extends Error {
  constructor(
    readonly status: number | null,
    message: string,
  ) {
    super(message);
    this.name = "ApiError";
  }
}

const INTERRUPTED = "The connection was interrupted before the answer arrived. Try again.";

/** Plain-language text for each failure, so the UI never shows raw server output. */
function messageFor(status: number): string {
  switch (status) {
    case 401:
      return "Your session has ended. Sign in again to continue.";
    case 403:
      return "This account can't ask questions here.";
    case 422:
      return "That question couldn't be sent. Keep it under 500 characters.";
    case 429:
      return "You've asked a lot of questions in a short time. Try again in a minute.";
    case 503:
      return "The service isn't available right now. Try again in a moment.";
    default:
      return "Something went wrong on our side. Try again.";
  }
}

async function send(path: string, token: string, init?: RequestInit): Promise<Response> {
  let response: Response;
  try {
    response = await fetch(`${API_URL}${path}`, {
      ...init,
      headers: {
        "Content-Type": "application/json",
        Authorization: `Bearer ${token}`,
      },
    });
  } catch {
    throw new ApiError(null, "Couldn't reach the server. Check your connection and try again.");
  }

  if (!response.ok) {
    throw new ApiError(response.status, messageFor(response.status));
  }
  return response;
}

async function request<T>(path: string, token: string, init?: RequestInit): Promise<T> {
  return (await (await send(path, token, init)).json()) as T;
}

export function fetchMe(token: string): Promise<Me> {
  return request<Me>("/me", token);
}

async function* readEvents(body: ReadableStream<Uint8Array>): AsyncGenerator<StreamEvent> {
  const reader = body.getReader();
  const decoder = new TextDecoder();
  let buffered = "";

  for (;;) {
    const { done, value } = await reader.read();
    buffered += decoder.decode(value, { stream: !done });
    const lines = buffered.split("\n");
    buffered = lines.pop() ?? "";
    for (const line of lines) {
      if (line.trim() !== "") yield JSON.parse(line) as StreamEvent;
    }
    if (done) break;
  }
  if (buffered.trim() !== "") yield JSON.parse(buffered) as StreamEvent;
}

/** Ask a question; onStep is called with each progress message until the answer arrives. */
export async function askQuestion(
  token: string,
  question: string,
  history: HistoryTurn[],
  onStep: (text: string) => void,
): Promise<AgentResult> {
  const response = await send("/chat/stream", token, {
    method: "POST",
    body: JSON.stringify({ question, history }),
  });
  if (!response.body) throw new ApiError(null, INTERRUPTED);

  try {
    for await (const event of readEvents(response.body)) {
      if (event.type === "step") onStep(event.text);
      else if (event.type === "result") return event.result;
      else throw new ApiError(null, event.message);
    }
  } catch (error) {
    if (error instanceof ApiError) throw error;
    throw new ApiError(null, INTERRUPTED);
  }
  throw new ApiError(null, INTERRUPTED);
}

/** Send a thumbs up or down for an answer, with an optional comment after a thumbs down. */
export async function sendFeedback(
  token: string,
  traceId: string,
  rating: FeedbackRating,
  comment: string,
): Promise<void> {
  await send("/feedback", token, {
    method: "POST",
    body: JSON.stringify({ trace_id: traceId, rating, comment }),
  });
}
