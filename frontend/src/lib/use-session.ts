"use client";

import type { Session } from "@supabase/supabase-js";
import { useEffect, useState } from "react";

import { getSupabase, isSupabaseConfigured } from "@/lib/supabase";

type SessionState = {
  loading: boolean;
  configured: boolean;
  session: Session | null;
};

export function useSession(): SessionState {
  const configured = isSupabaseConfigured();
  const [state, setState] = useState<{ loading: boolean; session: Session | null }>({
    loading: configured,
    session: null,
  });

  useEffect(() => {
    if (!configured) return;
    const supabase = getSupabase();

    supabase.auth.getSession().then(({ data }) => {
      setState({ loading: false, session: data.session });
    });
    const { data } = supabase.auth.onAuthStateChange((_event, session) => {
      setState({ loading: false, session });
    });
    return () => data.subscription.unsubscribe();
  }, [configured]);

  return { ...state, configured };
}
