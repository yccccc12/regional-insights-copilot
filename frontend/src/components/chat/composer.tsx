"use client";

import { type KeyboardEvent, type SyntheticEvent, useState } from "react";

import { Button } from "@/components/ui/button";

const MAX_LENGTH = 500;

type Props = {
  disabled: boolean;
  onSubmit: (question: string) => void;
};

export function Composer({ disabled, onSubmit }: Props) {
  const [value, setValue] = useState("");
  const question = value.trim();

  function submit(event?: SyntheticEvent<HTMLFormElement>) {
    event?.preventDefault();
    if (!question || disabled) return;
    onSubmit(question);
    setValue("");
  }

  function handleKeyDown(event: KeyboardEvent<HTMLTextAreaElement>) {
    if (event.key === "Enter" && !event.shiftKey) {
      event.preventDefault();
      submit();
    }
  }

  return (
    <form
      onSubmit={submit}
      className="flex items-end gap-2 rounded-xl border bg-background p-2 focus-within:border-ring focus-within:ring-3 focus-within:ring-ring/30"
    >
      <label htmlFor="question" className="sr-only">
        Your question
      </label>
      <textarea
        id="question"
        rows={1}
        maxLength={MAX_LENGTH}
        value={value}
        onChange={(event) => setValue(event.target.value)}
        onKeyDown={handleKeyDown}
        placeholder="Ask about sales, products or channels in your region"
        className="max-h-40 min-h-10 flex-1 resize-none bg-transparent px-2 py-2 outline-none placeholder:text-muted-foreground"
      />
      <Button
        type="submit"
        disabled={disabled || !question}
        className="h-10 px-4"
      >
        Ask
      </Button>
    </form>
  );
}
