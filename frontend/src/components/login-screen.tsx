"use client";

import { type SyntheticEvent, useState } from "react";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { SodaIllustration } from "@/components/soda-illustration";
import { getSupabase } from "@/lib/supabase";

export function LoginScreen() {
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  async function handleSubmit(event: SyntheticEvent<HTMLFormElement>) {
    event.preventDefault();
    setSubmitting(true);
    setError(null);
    const { error: signInError } = await getSupabase().auth.signInWithPassword({
      email,
      password,
    });
    if (signInError) {
      setError(
        signInError.status === 400
          ? "That email and password don't match. Check them and try again."
          : "Couldn't reach the sign-in service. Try again in a moment.",
      );
      setSubmitting(false);
    }
  }

  return (
    <main className="grid min-h-screen bg-primary text-primary-foreground lg:grid-cols-[minmax(0,1.1fr)_minmax(0,1fr)]">
      <div className="flex flex-col justify-between gap-12 px-6 py-10 sm:px-12 sm:py-14">
        <p className="font-heading text-lg font-semibold">
          Brightwave Beverages | Regional Insights Copilot
        </p>

        <div>
          <h1 className="text-5xl font-extrabold leading-[1.02] tracking-tight sm:text-7xl">
            Ask about your region. Get the answer and the data behind it.
          </h1>

          <form onSubmit={handleSubmit} className="mt-10 grid max-w-sm gap-4">
            <div className="grid gap-1.5">
              <Label htmlFor="email" className="text-white">
                Work email
              </Label>
              <Input
                id="email"
                type="email"
                autoComplete="email"
                required
                value={email}
                onChange={(event) => setEmail(event.target.value)}
                className="h-11 border-white/0 bg-white text-foreground"
              />
            </div>
            <div className="grid gap-1.5">
              <Label htmlFor="password" className="text-white">
                Password
              </Label>
              <Input
                id="password"
                type="password"
                autoComplete="current-password"
                required
                value={password}
                onChange={(event) => setPassword(event.target.value)}
                className="h-11 border-white/0 bg-white text-foreground"
              />
            </div>

            {error && (
              <p
                role="alert"
                className="rounded-md bg-black/25 px-3 py-2 text-sm"
              >
                {error}
              </p>
            )}

            <Button
              type="submit"
              disabled={submitting}
              className="h-11 bg-foreground text-base text-background hover:bg-foreground/85 focus-visible:ring-white/70"
            >
              {submitting ? "Signing in…" : "Sign in"}
            </Button>
          </form>
        </div>

        <p className="text-sm text-white/80">
          Answers come from your region&apos;s sales data only.
        </p>
      </div>

      <div className="hidden items-center justify-center lg:flex" aria-hidden>
        <SodaIllustration />
      </div>
    </main>
  );
}
