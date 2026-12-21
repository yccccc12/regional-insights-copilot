import { AnswerText } from "@/components/chat/answer-text";
import { ChartView } from "@/components/chat/chart-view";
import { FeedbackBar } from "@/components/chat/feedback-bar";
import { SourcesList } from "@/components/chat/sources-list";
import { StepList } from "@/components/chat/step-list";
import type { FeedbackRating } from "@/lib/types";
import type { Turn } from "@/lib/use-chat";

type Props = {
  turn: Turn;
  /** Without it, or without a trace id on the answer, the feedback buttons are not shown. */
  onFeedback?: (traceId: string, rating: FeedbackRating, comment: string) => Promise<void>;
};

export function TurnView({ turn, onFeedback }: Props) {
  const traceId = turn.result?.trace_id;

  return (
    <article className="py-8">
      <h2 className="border-l-[3px] border-primary pl-3 text-xl font-bold leading-snug sm:text-2xl">{turn.question}</h2>

      <div className="mt-5" aria-live="polite">
        {turn.status === "loading" && (
          <div>
            <StepList steps={turn.steps} running />
            <p className="mt-3 text-xs text-muted-foreground">This can take up to a minute.</p>
          </div>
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
            {traceId && onFeedback && (
              <FeedbackBar onSend={(rating, comment) => onFeedback(traceId, rating, comment)} />
            )}
            {turn.steps.length > 0 && (
              <details className="group mt-4 text-sm">
                <summary className="cursor-pointer list-none text-muted-foreground marker:hidden hover:text-foreground focus-visible:outline-2 focus-visible:outline-ring">
                  <span className="mr-1.5 inline-block transition-transform group-open:rotate-90">▸</span>
                  How this was worked out ({turn.steps.length} steps)
                </summary>
                <div className="mt-2">
                  <StepList steps={turn.steps} running={false} />
                </div>
              </details>
            )}
          </>
        )}
      </div>
    </article>
  );
}
