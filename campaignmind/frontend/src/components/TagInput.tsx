/**
 * TagInput — chip-style multi-value text input.
 *
 * Used wherever the brief or audience needs a list of short strings:
 * competitors, interests, pain points, competitor gaps, etc. Press Enter or
 * "," to commit a tag; Backspace at the start removes the most recent one.
 */
import { KeyboardEvent, useState } from "react";

type Props = {
  values: string[];
  onChange: (next: string[]) => void;
  placeholder?: string;
  ariaLabel?: string;
};

export default function TagInput({ values, onChange, placeholder, ariaLabel }: Props) {
  const [draft, setDraft] = useState("");

  function commit() {
    const cleaned = draft.trim();
    if (!cleaned) return;
    if (!values.includes(cleaned)) onChange([...values, cleaned]);
    setDraft("");
  }

  function remove(idx: number) {
    onChange(values.filter((_, i) => i !== idx));
  }

  function onKeyDown(e: KeyboardEvent<HTMLInputElement>) {
    if (e.key === "Enter" || e.key === ",") {
      e.preventDefault();
      commit();
    } else if (e.key === "Backspace" && !draft && values.length) {
      e.preventDefault();
      remove(values.length - 1);
    }
  }

  return (
    <div className="mt-1 flex flex-wrap items-center gap-1.5 rounded-lg border border-stone-200 bg-white px-2 py-1.5 focus-within:ring-2 focus-within:ring-brand/30">
      {values.map((v, i) => (
        <span
          key={`${v}-${i}`}
          className="inline-flex items-center gap-1 rounded-full bg-emerald-50 px-2.5 py-1 text-xs font-semibold text-brand-dark"
        >
          {v}
          <button
            type="button"
            aria-label={`Remove ${v}`}
            onClick={() => remove(i)}
            className="rounded-full text-brand-dark/60 transition-colors hover:text-brand-dark"
          >
            ×
          </button>
        </span>
      ))}
      <input
        aria-label={ariaLabel}
        value={draft}
        onChange={(e) => setDraft(e.target.value)}
        onKeyDown={onKeyDown}
        onBlur={commit}
        placeholder={values.length === 0 ? placeholder : "Add another…"}
        className="min-w-[140px] flex-1 bg-transparent px-1 py-1 text-sm outline-none"
      />
    </div>
  );
}
