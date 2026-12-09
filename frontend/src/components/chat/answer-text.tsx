import type { ReactNode } from "react";

import { type Block, type Inline, parseMarkdown } from "@/lib/markdown";

function renderInlines(inlines: Inline[]): ReactNode {
  return inlines.map((inline, index) => {
    switch (inline.kind) {
      case "bold":
        return <strong key={index}>{inline.text}</strong>;
      case "italic":
        return <em key={index}>{inline.text}</em>;
      case "code":
        return (
          <code key={index} className="rounded bg-muted px-1 py-0.5 font-mono text-[0.85em]">
            {inline.text}
          </code>
        );
      case "citation":
        return (
          <sup key={index} className="ml-0.5">
            <a
              href={`#source-${inline.text}`}
              aria-label={`Source ${inline.text}`}
              className="rounded px-0.5 text-xs font-medium text-primary hover:underline focus-visible:outline-2 focus-visible:outline-ring"
            >
              {inline.text}
            </a>
          </sup>
        );
      default:
        return <span key={index}>{renderUnverified(inline.text)}</span>;
    }
  });
}

/** Marks figures the checker could not match to the data, so they are never read as fact. */
function renderUnverified(text: string): ReactNode {
  const parts = text.split("[unverified]");
  if (parts.length === 1) return text;
  return parts.map((part, index) => (
    <span key={index}>
      {part}
      {index < parts.length - 1 && (
        <mark className="mx-0.5 rounded bg-red-ink/10 px-1 text-xs font-medium text-red-ink">unverified</mark>
      )}
    </span>
  ));
}

function renderBlock(block: Block, index: number): ReactNode {
  switch (block.kind) {
    case "heading":
      return (
        <h3 key={index} className="mt-7 border-l-[3px] border-primary pl-3 text-lg font-bold first:mt-0">
          {renderInlines(block.inlines)}
        </h3>
      );
    case "list": {
      const ListTag = block.ordered ? "ol" : "ul";
      return (
        <ListTag key={index} className={`mt-3 space-y-2 pl-5 ${block.ordered ? "list-decimal" : "list-disc"}`}>
          {block.items.map((item, itemIndex) => (
            <li key={itemIndex} className="pl-1 marker:text-primary" style={{ marginLeft: item.depth * 16 }}>
              {renderInlines(item.inlines)}
            </li>
          ))}
        </ListTag>
      );
    }
    case "rule":
      return <hr key={index} className="my-6" />;
    default:
      return (
        <p key={index} className="mt-3">
          {renderInlines(block.inlines)}
        </p>
      );
  }
}

export function AnswerText({ text }: { text: string }): ReactNode {
  return <div className="max-w-[68ch] text-[1.0625rem] leading-relaxed">{parseMarkdown(text).map(renderBlock)}</div>;
}
