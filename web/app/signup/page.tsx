"use client";
// Sign-up in four short steps. It is one form with every field always present, so going back loses nothing.
import { FormEvent, useRef, useState } from "react";
import { ArrowLeft } from "lucide-react";
import AuthShell from "@/components/AuthShell";
import { AllergyField, DietField, PlaceAndBudget, readProfile } from "@/components/PreferenceFields";
import SwitchLink from "@/components/SwitchLink";
import { api, ApiError, nextPage } from "@/lib/api";

const STEPS = [
  ["Create your account", "Then a few questions, so Genie knows your taste."],
  ["Where and how much?", "Genie looks in your city and keeps to your budget."],
  ["What's on your plate?", "Genie only shows dishes that fit."],
  ["Anything to avoid?", "Dishes that declare these are never shown or ordered."],
];

export default function SignupPage() {
  const [step, setStep] = useState(0);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const form = useRef<HTMLFormElement>(null);

  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    // Only the open step can show a "fill this in" message, so check that one.
    const invalid = form.current!.querySelector<HTMLInputElement>(`[data-step="${step}"] :invalid:not(fieldset)`);
    if (invalid) return void invalid.reportValidity();
    setError("");
    if (step < STEPS.length - 1) return setStep(step + 1);
    const data = new FormData(form.current!);
    setBusy(true);
    try {
      await api("/signup", "POST", { email: data.get("email"), password: data.get("password"), ...readProfile(data) });
      window.location.assign(nextPage());
    } catch (problem) {
      setError((problem as Error).message);
      if (problem instanceof ApiError && /email|password/i.test(problem.message)) setStep(0);
      setBusy(false);
    }
  }

  return (
    <AuthShell title={STEPS[step][0]} note={STEPS[step][1]}>
      <div className="progress" role="img" aria-label={`Step ${step + 1} of ${STEPS.length}`}>{STEPS.map((_, i) => <i key={i} className={i <= step ? "on" : ""} />)}</div>
      <form className="fields" ref={form} onSubmit={submit} noValidate>
        <div data-step="0" hidden={step !== 0}>
          <label htmlFor="email">Email</label>
          <input id="email" name="email" type="email" autoComplete="email" required />
          <label htmlFor="password">Password, at least 8 characters</label>
          <input id="password" name="password" type="password" autoComplete="new-password" minLength={8} required />
        </div>
        <div data-step="1" hidden={step !== 1}><PlaceAndBudget /></div>
        <div data-step="2" hidden={step !== 2}><DietField /></div>
        <div data-step="3" hidden={step !== 3}><AllergyField /></div>
        {error && <p className="problem" role="alert">{error}</p>}
        <div className="move">
          {step > 0 && <button type="button" onClick={() => setStep(step - 1)}><ArrowLeft aria-hidden="true" />Back</button>}
          <button className="primary" disabled={busy}>{busy ? "Setting your table" : step < STEPS.length - 1 ? "Continue" : "Start ordering"}</button>
        </div>
      </form>
      <p>Already have an account? <SwitchLink to="/login">Log in</SwitchLink></p>
    </AuthShell>
  );
}
