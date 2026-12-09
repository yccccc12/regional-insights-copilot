import { describe, expect, it } from "vitest";

import { parseInline, parseMarkdown } from "@/lib/markdown";

describe("parseMarkdown", () => {
  it("turns a bold line into a heading", () => {
    const blocks = parseMarkdown("**Observations**\n- North sold 38,482 units");

    expect(blocks[0]).toEqual({ kind: "heading", inlines: [{ kind: "text", text: "Observations" }] });
    expect(blocks[1]).toMatchObject({ kind: "list", ordered: false });
  });

  it("groups consecutive bullets into one list", () => {
    const blocks = parseMarkdown("- one\n- two\n- three");

    expect(blocks).toHaveLength(1);
    expect(blocks[0]).toMatchObject({ kind: "list", items: [{}, {}, {}] });
  });

  it("joins wrapped lines into one paragraph", () => {
    const blocks = parseMarkdown("first line\nsecond line");

    expect(blocks).toEqual([{ kind: "paragraph", inlines: [{ kind: "text", text: "first line second line" }] }]);
  });

  it("keeps HTML as plain text", () => {
    const [block] = parseMarkdown("<script>alert(1)</script>");

    expect(block).toEqual({ kind: "paragraph", inlines: [{ kind: "text", text: "<script>alert(1)</script>" }] });
  });
});

describe("parseInline", () => {
  it("finds source citations", () => {
    expect(parseInline("Sold 6,500 units. [1][2]")).toEqual([
      { kind: "text", text: "Sold 6,500 units. " },
      { kind: "citation", text: "1" },
      { kind: "citation", text: "2" },
    ]);
  });

  it("leaves other bracketed text alone", () => {
    expect(parseInline("[unverified] and [note]").every((part) => part.kind === "text")).toBe(true);
  });

  it("finds bold, italic and code", () => {
    expect(parseInline("a **b** *c* `d`").map((part) => part.kind)).toEqual([
      "text",
      "bold",
      "text",
      "italic",
      "text",
      "code",
    ]);
  });
});
