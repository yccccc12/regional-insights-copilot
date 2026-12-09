/**
 * A small renderer for the answer format the agent writes: headings, bold lines,
 * paragraphs, lists and inline bold/italic/code. Everything stays plain text, so
 * nothing from the model is ever interpreted as HTML.
 */

export type Inline = { kind: "text" | "bold" | "italic" | "code" | "citation"; text: string };
export type ListItem = { inlines: Inline[]; depth: number };

export type Block =
  | { kind: "heading"; inlines: Inline[] }
  | { kind: "paragraph"; inlines: Inline[] }
  | { kind: "list"; ordered: boolean; items: ListItem[] }
  | { kind: "rule" };

// [1], [2]: the backend tags each line with the query numbers its figures came from.
const INLINE = /(\*\*[^*]+\*\*|\*[^*\s][^*]*\*|`[^`]+`|\[\d{1,2}\])/;
const LIST_ITEM = /^(\s*)([-*•]|\d+[.)])\s+(.*)$/;
const HEADING = /^#{1,6}\s+(.*)$/;
const BOLD_LINE = /^\*\*([^*]+)\*\*:?$/;
const RULE = /^(-{3,}|\*{3,})$/;

export function parseInline(text: string): Inline[] {
  return text
    .split(INLINE)
    .filter((part) => part !== "")
    .map((part): Inline => {
      if (part.startsWith("**") && part.endsWith("**") && part.length > 4) {
        return { kind: "bold", text: part.slice(2, -2) };
      }
      if (/^\[\d{1,2}\]$/.test(part)) {
        return { kind: "citation", text: part.slice(1, -1) };
      }
      if (part.startsWith("`") && part.endsWith("`") && part.length > 2) {
        return { kind: "code", text: part.slice(1, -1) };
      }
      if (part.startsWith("*") && part.endsWith("*") && part.length > 2) {
        return { kind: "italic", text: part.slice(1, -1) };
      }
      return { kind: "text", text: part };
    });
}

function depthOf(indent: string): number {
  return Math.min(Math.floor(indent.replaceAll("\t", "  ").length / 2), 2);
}

export function parseMarkdown(source: string): Block[] {
  const blocks: Block[] = [];
  let paragraph: string[] = [];

  const flushParagraph = () => {
    if (paragraph.length > 0) {
      blocks.push({ kind: "paragraph", inlines: parseInline(paragraph.join(" ")) });
      paragraph = [];
    }
  };

  for (const rawLine of source.split("\n")) {
    const line = rawLine.trimEnd();
    const trimmed = line.trim();

    if (trimmed === "") {
      flushParagraph();
      continue;
    }

    const item = LIST_ITEM.exec(line);
    if (item && !RULE.test(trimmed)) {
      flushParagraph();
      const ordered = /\d/.test(item[2]);
      const entry: ListItem = { inlines: parseInline(item[3]), depth: depthOf(item[1]) };
      const last = blocks[blocks.length - 1];
      if (last?.kind === "list" && last.ordered === ordered) {
        last.items.push(entry);
      } else {
        blocks.push({ kind: "list", ordered, items: [entry] });
      }
      continue;
    }

    const heading = HEADING.exec(trimmed);
    const boldLine = BOLD_LINE.exec(trimmed);
    if (heading) {
      flushParagraph();
      blocks.push({ kind: "heading", inlines: parseInline(heading[1]) });
    } else if (boldLine) {
      flushParagraph();
      blocks.push({ kind: "heading", inlines: [{ kind: "text", text: boldLine[1] }] });
    } else if (RULE.test(trimmed)) {
      flushParagraph();
      blocks.push({ kind: "rule" });
    } else {
      paragraph.push(trimmed);
    }
  }

  flushParagraph();
  return blocks;
}
