"use client";
// Speak instead of typing, with the browser's own speech recognition. The words go into the message box, where the user
// can edit them, and nothing is sent until they press Send. The button is not shown in browsers without this feature.
import { useEffect, useRef, useState } from "react";
import { Mic, Square } from "lucide-react";

type Recognition = {
  lang: string;
  interimResults: boolean;
  onresult: (event: { results: ArrayLike<ArrayLike<{ transcript: string }>> }) => void;
  onerror: (event: { error: string }) => void;
  onend: () => void;
  start: () => void;
  abort: () => void;
  stop: () => void;
};
type SpeechWindow = { SpeechRecognition?: new () => Recognition; webkitSpeechRecognition?: new () => Recognition };

const PROBLEMS: Record<string, string> = {
  "not-allowed": "The microphone is blocked. Allow it in your browser's site settings, or type instead.",
  "audio-capture": "No microphone was found. Please type instead.",
  "no-speech": "I didn't hear anything. Tap the microphone and try again.",
  network: "Your browser's speech service can't be reached. Please type instead.",
};
const LANGUAGES = [{ code: "en-IN", short: "EN", name: "English" }, { code: "hi-IN", short: "हिं", name: "Hindi" }];

export default function VoiceButton({ disabled, draft, onText, onNote }: { disabled: boolean; draft: string; onText: (text: string) => void; onNote: (note: string) => void }) {
  const [supported, setSupported] = useState(false);
  const [listening, setListening] = useState(false);
  const [language, setLanguage] = useState(0);
  const recognition = useRef<Recognition | null>(null);

  useEffect(() => {
    const browser = window as unknown as SpeechWindow;
    setSupported(Boolean(browser.SpeechRecognition ?? browser.webkitSpeechRecognition));
    return () => recognition.current?.abort();
  }, []);
  useEffect(() => {
    if (disabled) recognition.current?.abort(); // the message was sent, so late words must not land in the empty box
  }, [disabled]);

  function start() {
    const browser = window as unknown as SpeechWindow;
    const listener = new (browser.SpeechRecognition ?? browser.webkitSpeechRecognition)!();
    const before = draft.trim() ? draft.trim() + " " : "";
    let problem = PROBLEMS["no-speech"]; // until some words arrive
    listener.lang = LANGUAGES[language].code;
    listener.interimResults = true;
    listener.onresult = (event) => {
      const heard = Array.from(event.results, (result) => result[0].transcript).join("").trim();
      if (recognition.current !== listener || !heard) return; // Edge sometimes sends an empty result
      problem = "";
      onText(before + heard);
    };
    listener.onerror = ({ error }) => {
      if (error !== "aborted") problem = PROBLEMS[error] ?? "Voice didn't work this time. Please type instead.";
    };
    listener.onend = () => {
      if (recognition.current !== listener) return;
      recognition.current = null;
      setListening(false);
      onNote(problem || "Check the words, then press Send.");
    };
    recognition.current = listener;
    setListening(true);
    onNote("Listening. Your browser turns speech into text.");
    listener.start();
  }

  if (!supported) return null;
  const { short, name } = LANGUAGES[language];
  return (
    <span className="voice">
      <button type="button" className="language" disabled={disabled || listening} onClick={() => setLanguage(1 - language)} aria-label={`Speaking ${name}. Change language`}>{short}</button>
      <button type="button" className={listening ? "mic on" : "mic"} disabled={disabled} aria-pressed={listening} aria-label={listening ? "Stop listening" : "Speak your message"} onClick={() => (listening ? recognition.current?.stop() : start())}>
        {listening ? <Square aria-hidden="true" /> : <Mic aria-hidden="true" />}
      </button>
    </span>
  );
}
