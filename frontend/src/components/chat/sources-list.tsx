import type { Source } from "@/lib/types";

export function SourcesList({ sources }: { sources: Source[] }) {
  if (sources.length === 0) return null;

  return (
    <section aria-label="Data sources" className="mt-8 border-t pt-4">
      <h4 className="text-sm font-semibold">
        Where this came from ({sources.length} {sources.length === 1 ? "query" : "queries"})
      </h4>
      <ul className="mt-2 divide-y">
        {sources.map((source, index) => (
          <li key={index} id={`source-${index + 1}`}>
            <details className="group py-2">
              <summary className="cursor-pointer list-none text-sm text-muted-foreground marker:hidden hover:text-foreground focus-visible:outline-2 focus-visible:outline-ring">
                <span className="mr-1.5 inline-block transition-transform group-open:rotate-90">▸</span>
                <span className="mr-1.5 font-medium text-foreground">{index + 1}.</span>
                {source.purpose}
              </summary>
              <pre className="mt-2 overflow-x-auto rounded-md bg-muted p-3 font-mono text-xs leading-relaxed">
                {source.sql}
              </pre>
            </details>
          </li>
        ))}
      </ul>
    </section>
  );
}
