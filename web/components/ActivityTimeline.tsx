"use client";
// What Genie really did. Each step is one tool call: nothing is shown that did not happen.
import { useState } from "react";
import { Check, ChevronDown, LoaderCircle, X } from "lucide-react";
import { Step } from "@/lib/api";

const LABELS: Record<string, [string, string]> = {
  search_restaurants: ["Searching dishes that fit your limits", "Searched dishes that fit your limits"],
  get_menu: ["Reading the menu", "Read the menu"],
  add_to_cart: ["Updating your cart", "Updated your cart"],
  view_cart: ["Looking at your cart", "Looked at your cart"],
  preview_order: ["Checking diet, allergens, budget and time", "Checked diet, allergens, budget and time"],
  place_order: ["Placing your order", "Placed your order"],
  track_order: ["Checking your order", "Checked your order"],
  cancel_order: ["Cancelling your order", "Cancelled your order"],
};

/** One line for the closed timeline, such as "Searched dishes, updated your cart and ran the safety checks". */
const SHORT: Record<string, string> = {
  search_restaurants: "searched dishes", get_menu: "read the menu", add_to_cart: "updated your cart", view_cart: "looked at your cart",
  preview_order: "ran the safety checks", place_order: "placed your order", track_order: "checked your order", cancel_order: "cancelled your order",
};
function sentence(steps: Step[]) {
  const done = [...new Set(steps.filter((s) => s.ok).map((s) => SHORT[s.name] ?? s.name))];
  if (!done.length) return "Nothing was changed";
  const text = done.length > 1 ? `${done.slice(0, -1).join(", ")} and ${done[done.length - 1]}` : done[0];
  return text[0].toUpperCase() + text.slice(1);
}

const stateOf = (step: Step) => (step.ok === null ? "running" : step.ok ? "done" : "failed");

export default function ActivityTimeline({ steps, writing }: { steps: Step[]; writing: boolean }) {
  const [choice, setChoice] = useState<boolean | null>(null);
  const [details, setDetails] = useState(false);
  const open = choice ?? writing;
  const failed = steps.filter((s) => s.ok === false).length;
  const running = steps.find((s) => s.ok === null);
  if (!steps.length && !writing) return null;

  const title = running ? LABELS[running.name]?.[0] ?? running.name
    : writing ? (steps.length ? "Writing a reply" : "Reading your request")
    : `${sentence(steps)}${failed ? `. ${failed} ${failed === 1 ? "step was" : "steps were"} refused` : ""}`;
  return (
    <div className="activity">
      <button className="head" aria-expanded={open} onClick={() => setChoice(!open)} disabled={!steps.length}>
        {writing ? <LoaderCircle className="spin" aria-hidden="true" /> : <Check aria-hidden="true" />}
        <span role="status">{title}</span>
        {steps.length > 0 && <ChevronDown className="arrow" aria-hidden="true" />}
      </button>
      {open && steps.length > 0 && (
        <div className="steps">
          <ol>
            {steps.map((step, i) => (
              <li key={i} className={stateOf(step)}>
                {step.ok === null ? <LoaderCircle className="spin" aria-label="Running" /> : step.ok ? <Check aria-label="Done" /> : <X aria-label="Refused" />}
                <div>
                  <b>{LABELS[step.name]?.[step.ok ? 1 : 0] ?? step.name}</b>
                  {step.summary && <span>{step.ok === false ? step.summary.replace(/^[A-Z_]+: /, "") : step.summary}</span>}
                  {details && <code>{step.name}({JSON.stringify(step.args)}){step.summary && `\n→ ${step.summary}`}</code>}
                </div>
              </li>
            ))}
          </ol>
          <button className="link" aria-pressed={details} onClick={() => setDetails(!details)}>{details ? "Hide tool details" : "View tool details"}</button>
        </div>
      )}
    </div>
  );
}
