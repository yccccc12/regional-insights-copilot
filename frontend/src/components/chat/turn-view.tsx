import { AnswerText } from "@/components/chat/answer-text";
import { ChartView } from "@/components/chat/chart-view";
import { SourcesList } from "@/components/chat/sources-list";
import type { Turn } from "@/lib/use-chat";

export function TurnView({ turn }: { turn: Turn }) {
  return (
    <article className="py-8">
      <h2 className="border-l-[3px] border-primary pl-3 text-xl font-bold leading-snug sm:text-2xl">{turn.question}</h2>

      <div className="mt-5" aria-live="polite">
        {turn.status === "loading" && (
          <p className="flex items-center gap-2.5 text-muted-foreground">
            <span className="size-2 animate-pulse rounded-full bg-primary" aria-hidden />
            Checking your region&apos;s sales data. This can take up to a minute.
          </p>
        )}

        {turn.status === "error" && (
          <p role="alert" className="rounded-md border border-red-ink/30 bg-red-ink/5 px-4 py-3 text-red-ink">
            {turn.error}
          </p>
        )}

        {turn.status === "done" && turn.result && (
          <>
            <AnswerText text={turn.result.answer} />
            {turn.result.charts.map((chart, index) => (
              <ChartView key={index} chart={chart} />
            ))}
            <SourcesList sources={turn.result.sources} />
          </>
        )}
      </div>
    </article>
  );
}
