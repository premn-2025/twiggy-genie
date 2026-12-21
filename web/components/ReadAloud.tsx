"use client";
// Reads each new reply aloud with a voice that is on this device, so the text goes nowhere.
// It waits for the whole reply, because the server can still correct the text while it is being written.
import { useEffect, useRef, useState } from "react";
import { Square, Volume2, VolumeX } from "lucide-react";
import { pickVoice, sayable } from "@/lib/words";

const MUTED = "genie-muted"; // in localStorage, so the choice survives a reload

export default function ReadAloud({ reply, busy }: { reply: string; busy: boolean }) {
  const [muted, setMuted] = useState(false);
  const [note, setNote] = useState("");
  const [speaking, setSpeaking] = useState(false);
  const current = useRef<SpeechSynthesisUtterance | null>(null);
  const answering = useRef(false); // a reply is being written, so old replies stay quiet when the page opens

  useEffect(() => {
    setMuted(localStorage.getItem(MUTED) === "yes");
    window.speechSynthesis?.getVoices(); // Chrome loads the list only when asked
    return () => window.speechSynthesis?.cancel();
  }, []);

  useEffect(() => {
    if (busy) window.speechSynthesis?.cancel();
    else if (answering.current && reply && !muted) speak(reply);
    answering.current = busy;
  }, [busy]); // eslint-disable-line react-hooks/exhaustive-deps

  function speak(text: string) {
    const voice = pickVoice(text, window.speechSynthesis?.getVoices() ?? []);
    setNote(voice ? "" : "This device has no voice for this reply");
    if (!voice) return;
    const words = new SpeechSynthesisUtterance(sayable(text));
    words.voice = voice;
    words.lang = voice.lang;
    words.onend = words.onerror = () => current.current === words && setSpeaking(false); // also runs after cancel()
    current.current = words;
    setSpeaking(true); // before the sound starts, so a slow voice can be stopped too
    window.speechSynthesis.speak(words);
  }

  function toggle() {
    if (!muted) window.speechSynthesis?.cancel();
    localStorage.setItem(MUTED, muted ? "no" : "yes");
    setMuted(!muted);
    setNote("");
  }

  return (
    <div className="aloud">
      {note && <span role="status">{note}</span>}
      {speaking && <button type="button" onClick={() => window.speechSynthesis.cancel()}><Square aria-hidden="true" />Stop</button>}
      <button type="button" onClick={toggle} aria-label={muted ? "Read replies aloud" : "Mute spoken replies"}>
        {muted ? <VolumeX aria-hidden="true" /> : <Volume2 aria-hidden="true" />}{muted ? "Muted" : "Mute"}
      </button>
    </div>
  );
}
