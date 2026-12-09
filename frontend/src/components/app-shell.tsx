"use client";

import { useEffect, useState } from "react";

import { ChatView } from "@/components/chat/chat-view";
import { LoginScreen } from "@/components/login-screen";
import { Button } from "@/components/ui/button";
import { ApiError, fetchMe } from "@/lib/api";
import { getSupabase } from "@/lib/supabase";
import type { Me } from "@/lib/types";
import { useSession } from "@/lib/use-session";

type MeState = { status: "loading" } | { status: "ready"; me: Me } | { status: "error"; message: string };

function Notice({ title, children }: { title: string; children?: React.ReactNode }) {
  return (
    <main className="mx-auto flex min-h-screen max-w-md flex-col justify-center gap-3 px-6">
      <h1 className="text-2xl font-bold">{title}</h1>
      {children}
    </main>
  );
}

export function AppShell() {
  const { loading, configured, session } = useSession();
  const [meState, setMeState] = useState<MeState>({ status: "loading" });
  const accessToken = session?.access_token;

  useEffect(() => {
    if (!accessToken) return;
    let cancelled = false;
    fetchMe(accessToken)
      .then((me) => !cancelled && setMeState({ status: "ready", me }))
      .catch((error: unknown) => {
        if (cancelled) return;
        const message = error instanceof ApiError ? error.message : "Something went wrong. Try again.";
        setMeState({ status: "error", message });
      });
    return () => {
      cancelled = true;
    };
  }, [accessToken]);

  if (!configured) {
    return (
      <Notice title="Sign-in isn't set up">
        <p className="text-muted-foreground">
          Add NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY to frontend/.env.local (see .env.example) and restart the dev server.
        </p>
      </Notice>
    );
  }
  if (loading) return <Notice title="Loading…" />;
  if (!session) return <LoginScreen />;

  if (meState.status === "loading") return <Notice title="Loading your region…" />;
  if (meState.status === "error") {
    return (
      <Notice title="Couldn't load your account">
        <p className="text-muted-foreground">{meState.message}</p>
        <Button variant="outline" className="w-fit" onClick={() => void getSupabase().auth.signOut()}>
          Sign out
        </Button>
      </Notice>
    );
  }
  if (meState.me.role !== "regional_manager") {
    return (
      <Notice title="This account can't ask questions">
        <p className="text-muted-foreground">Questions are available to regional managers only.</p>
        <Button variant="outline" className="w-fit" onClick={() => void getSupabase().auth.signOut()}>
          Sign out
        </Button>
      </Notice>
    );
  }

  const fullName: unknown = session.user.user_metadata?.full_name;
  return <ChatView me={meState.me} fullName={typeof fullName === "string" ? fullName : undefined} />;
}
