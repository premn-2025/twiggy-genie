"use client";
import { useRef, useState } from "react";
import { ArrowUp } from "lucide-react";
import { useApp } from "@/lib/store";
import VoiceButton from "./VoiceButton";

export default function Composer({ placeholder, focusOnLoad = false }: { placeholder: string; focusOnLoad?: boolean }) {
  const { send, busy } = useApp();
  const [draft, setDraft] = useState("");
  const [spoken, setSpoken] = useState(false); // some of the draft came from the microphone
  const [voiceNote, setVoiceNote] = useState("");
  const input = useRef<HTMLTextAreaElement>(null);

  function change(text: string) {
    setDraft(text);
    setVoiceNote("");
    if (!text) setSpoken(false);
  }

  function submit() {
    const message = draft.trim();
    if (!message || busy) return;
    change("");
    send({ message, voice: spoken }, message);
  }

  return (
    <form className="composer" onSubmit={(e) => { e.preventDefault(); submit(); }} onClick={() => input.current?.focus()}>
      <label htmlFor="message" className="hidden">Message to Genie</label>
      <textarea
        id="message" ref={input} rows={1} maxLength={1000} value={draft} placeholder={placeholder} autoFocus={focusOnLoad}
        onChange={(e) => change(e.target.value)}
        onKeyDown={(e) => {
          if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) {
            e.preventDefault();
            submit();
          }
        }}
      />
      <VoiceButton
        disabled={busy} onNote={setVoiceNote}
        onText={(heard) => { setDraft((typed) => `${typed.trim()} ${heard}`.trim().slice(0, 1000)); setSpoken(true); }}
      />
      <button type="submit" className="send" disabled={busy || !draft.trim()} aria-label="Send"><ArrowUp aria-hidden="true" /></button>
      {voiceNote && <p className="voiceNote" role="status">{voiceNote}</p>}
    </form>
  );
}
