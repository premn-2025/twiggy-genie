"use client";
// Speak instead of typing. MediaRecorder records until the user taps stop, or for a minute, so a pause does not end it.
// Our server turns the recording into words. They go into the message box, where the user can edit them, and nothing is sent until they press Send.
import { useEffect, useRef, useState } from "react";
import { LoaderCircle, Mic, Square } from "lucide-react";
import { transcribe } from "@/lib/api";

const MAX_SECONDS = 60;
const NOTHING = "I didn't hear any words. Check your microphone and try again.";
const FORMATS = ["audio/webm;codecs=opus", "audio/ogg;codecs=opus", "audio/mp4"]; // Chrome, Edge, Brave and Firefox; older Firefox; Safari
const SPEECH = [{ code: "en", short: "EN", name: "English" }, { code: "hinglish", short: "Mix", name: "Hinglish" }, { code: "hi", short: "हिं", name: "Hindi" }];
const QUIET = 0.01; // the loudest moment of a muted microphone is far below this. Whisper invents words when it is sent silence
const PROBLEMS: Record<string, string> = {
  NotAllowedError: "The microphone is blocked. Allow it in your browser's site settings, or type instead.",
  NotFoundError: "No microphone was found. Connect one, or type instead.",
  NotReadableError: "Another app is using the microphone. Close it and try again, or type instead.",
};

async function isSilent(audio: Blob) {
  try {
    const sound = await new OfflineAudioContext(1, 1, 16000).decodeAudioData(await audio.arrayBuffer());
    return sound.getChannelData(0).every((level) => Math.abs(level) < QUIET);
  } catch {
    return false; // this browser can't check, so let the server decide
  }
}

export default function VoiceButton({ disabled, onText, onNote }: { disabled: boolean; onText: (heard: string) => void; onNote: (note: string) => void }) {
  const [state, setState] = useState<"ready" | "asking" | "recording" | "reading">("ready");
  const [seconds, setSeconds] = useState(0);
  const [language, setLanguage] = useState(0);
  const recorder = useRef<MediaRecorder | null>(null);
  const attempt = useRef(0); // goes up on cancel, so a late answer is ignored

  /** Stop, let go of the microphone, and drop anything still on its way. */
  function cancel() {
    attempt.current += 1;
    recorder.current?.stream.getTracks().forEach((track) => track.stop());
    recorder.current = null;
    setState("ready");
  }
  useEffect(() => cancel, []);
  useEffect(() => {
    if (disabled) cancel(); // the message was sent, so late words must not land in the empty box
  }, [disabled]);
  useEffect(() => {
    if (state !== "recording") return;
    const started = Date.now();
    const timer = setInterval(() => {
      const passed = Math.floor((Date.now() - started) / 1000);
      setSeconds(passed);
      if (passed >= MAX_SECONDS) recorder.current?.stop();
    }, 250);
    return () => clearInterval(timer);
  }, [state]);

  async function start() {
    window.speechSynthesis?.cancel(); // Genie must not talk into the recording
    const mine = ++attempt.current;
    if (!navigator.mediaDevices?.getUserMedia || typeof MediaRecorder === "undefined") return onNote("This browser can't record sound here. Please type instead.");
    setState("asking");
    onNote("Allow the microphone to speak your message.");
    let stream: MediaStream;
    try {
      stream = await navigator.mediaDevices.getUserMedia({ audio: true });
    } catch (error) {
      if (mine !== attempt.current) return;
      setState("ready");
      return onNote(PROBLEMS[(error as DOMException).name] ?? "The microphone didn't start. Please type instead.");
    }
    if (mine !== attempt.current) return stream.getTracks().forEach((track) => track.stop());

    const pieces: Blob[] = [];
    const recording = new MediaRecorder(stream, { mimeType: FORMATS.find((f) => MediaRecorder.isTypeSupported(f)), audioBitsPerSecond: 32000 });
    recording.ondataavailable = (event) => pieces.push(event.data);
    recording.onstop = async () => {
      stream.getTracks().forEach((track) => track.stop()); // turns off the browser's microphone light
      if (mine !== attempt.current) return;
      setState("reading");
      onNote("Turning your words into text.");
      let note = "Check the words, then press Send.";
      try {
        const audio = new Blob(pieces, { type: recording.mimeType });
        const heard = (await isSilent(audio)) ? "" : await transcribe(audio, SPEECH[language].code);
        if (mine !== attempt.current) return;
        if (heard) onText(heard);
        else note = NOTHING;
      } catch (error) {
        if (mine !== attempt.current) return;
        note = navigator.onLine ? (error as Error).message : "You are offline. Please try again when you are connected.";
      }
      setState("ready");
      onNote(note);
    };
    recorder.current = recording;
    recording.start();
    setSeconds(0);
    setState("recording");
    onNote("Listening. Tap the square when you're done. Groq turns the audio into text, and we don't keep it.");
  }

  const { short, name } = SPEECH[language];
  const recording = state === "recording";
  return (
    <span className="voice">
      {recording ? <span className="length" role="timer" aria-label="Recording time">0:{String(Math.min(seconds, 59)).padStart(2, "0")}</span>
        : <button type="button" className="language" disabled={disabled || state !== "ready"} onClick={() => setLanguage((language + 1) % SPEECH.length)} aria-label={`Speaking ${name}. Change language`}>{short}</button>}
      <button type="button" className={recording ? "mic on" : "mic"} disabled={disabled || state === "asking" || state === "reading"} aria-pressed={recording} aria-label={recording ? "Stop recording" : "Speak your message"} onClick={() => (recording ? recorder.current?.stop() : start())}>
        {recording ? <Square aria-hidden="true" /> : state === "reading" ? <LoaderCircle className="spin" aria-hidden="true" /> : <Mic aria-hidden="true" />}
      </button>
    </span>
  );
}
