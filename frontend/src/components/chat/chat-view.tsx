"use client";

import { useCallback, useEffect, useRef } from "react";

import { Composer } from "@/components/chat/composer";
import { TurnView } from "@/components/chat/turn-view";
import { Button } from "@/components/ui/button";
import { getSupabase } from "@/lib/supabase";
import type { Me } from "@/lib/types";
import { useChat } from "@/lib/use-chat";

const EXAMPLE_QUESTIONS = [
  "How did Sprite perform in Q3 2026 compared with target?",
  "Why did Pepsi sales drop from August to September?",
  "Which channels grew fastest this year?",
];

export function ChatView({ me, fullName }: { me: Me; fullName?: string }) {
  const firstName = fullName?.trim().split(/\s+/)[0];
  const getToken = useCallback(async () => {
    const { data } = await getSupabase().auth.getSession();
    return data.session?.access_token ?? null;
  }, []);
  const signOut = useCallback(() => void getSupabase().auth.signOut(), []);
  const { turns, busy, ask, giveFeedback, reset } = useChat({ getToken, onSessionExpired: signOut });

  const bottomRef = useRef<HTMLDivElement>(null);
  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth", block: "end" });
  }, [turns]);

  return (
    <div className="flex min-h-screen flex-col">
      <header className="border-b">
        <div className="mx-auto flex h-14 max-w-3xl items-center justify-between px-4">
          <p className="font-heading font-bold">
            <span className="mr-2 inline-block size-2.5 rounded-full bg-primary" aria-hidden />
            {firstName ? `Welcome, ${firstName}!` : "Welcome!"}
          </p>
          <div className="flex items-center gap-3">
            <span className="hidden text-sm text-muted-foreground sm:inline">
              {me.region_name ? `${me.region_name} region` : "Your region"}
            </span>
            {turns.length > 0 && (
              <Button variant="outline" size="sm" onClick={reset} disabled={busy}>
                New chat
              </Button>
            )}
            <Button variant="ghost" size="sm" onClick={signOut}>
              Sign out
            </Button>
          </div>
        </div>
      </header>

      <main className="mx-auto w-full max-w-3xl flex-1 divide-y px-4">
        {turns.length === 0 ? (
          <section className="py-16 sm:py-24">
            <h1 className="max-w-xl text-4xl font-extrabold leading-tight tracking-tight sm:text-5xl">
              What do you want to know about {me.region_name ?? "your region"}?
            </h1>
            <ul className="mt-8 grid gap-2">
              {EXAMPLE_QUESTIONS.map((example) => (
                <li key={example}>
                  <button
                    type="button"
                    onClick={() => void ask(example)}
                    disabled={busy}
                    className="w-full rounded-lg border px-4 py-3 text-left transition-colors hover:border-primary hover:text-red-ink focus-visible:outline-2 focus-visible:outline-ring"
                  >
                    {example}
                  </button>
                </li>
              ))}
            </ul>
          </section>
        ) : (
          turns.map((turn) => <TurnView key={turn.id} turn={turn} onFeedback={giveFeedback} />)
        )}
        <div ref={bottomRef} />
      </main>

      <div className="sticky bottom-0 border-t bg-background/95 backdrop-blur">
        <div className="mx-auto max-w-3xl px-4 py-3">
          <Composer disabled={busy} onSubmit={(question) => void ask(question)} />
        </div>
      </div>
    </div>
  );
}
