import type { AgentResult, Me } from "@/lib/types";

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

async function request<T>(path: string, token: string, init?: RequestInit): Promise<T> {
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
  return (await response.json()) as T;
}

export function fetchMe(token: string): Promise<Me> {
  return request<Me>("/me", token);
}

export function askQuestion(token: string, question: string): Promise<AgentResult> {
  return request<AgentResult>("/chat", token, {
    method: "POST",
    body: JSON.stringify({ question }),
  });
}
