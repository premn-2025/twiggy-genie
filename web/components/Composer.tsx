"use client";
import { useRef, useState } from "react";
import { ArrowUp } from "lucide-react";
import { useApp } from "@/lib/store";

export default function Composer({ placeholder, focusOnLoad = false }: { placeholder: string; focusOnLoad?: boolean }) {
  const { send, busy } = useApp();
  const [draft, setDraft] = useState("");
  const input = useRef<HTMLTextAreaElement>(null);

  function submit() {
    const message = draft.trim();
    if (!message || busy) return;
    setDraft("");
    send({ message }, message);
  }

  return (
    <form className="composer" onSubmit={(e) => { e.preventDefault(); submit(); }} onClick={() => input.current?.focus()}>
      <label htmlFor="message" className="hidden">Message to Genie</label>
      <textarea
        id="message" ref={input} rows={1} maxLength={1000} value={draft} placeholder={placeholder} autoFocus={focusOnLoad}
        onChange={(e) => setDraft(e.target.value)}
        onKeyDown={(e) => {
          if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) {
            e.preventDefault();
            submit();
          }
        }}
      />
      <button type="submit" className="send" disabled={busy || !draft.trim()} aria-label="Send"><ArrowUp aria-hidden="true" /></button>
    </form>
  );
}
