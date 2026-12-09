/** What the agent is doing, one line per step. The last step is pulsing while the turn is loading. */
export function StepList({ steps, running }: { steps: string[]; running: boolean }) {
  const items = steps.length > 0 ? steps : running ? ["Getting started"] : [];

  return (
    <ol className="space-y-1.5 text-sm" aria-label="Progress">
      {items.map((step, index) => {
        const active = running && index === items.length - 1;
        return (
          <li key={index} className={active ? "flex items-center gap-2.5" : "flex items-center gap-2.5 text-muted-foreground"}>
            {active ? (
              <span className="size-2 shrink-0 animate-pulse rounded-full bg-primary" aria-hidden />
            ) : (
              <span className="w-2 shrink-0 text-center text-xs text-primary" aria-hidden>
                ✓
              </span>
            )}
            {step}
          </li>
        );
      })}
    </ol>
  );
}
