"use client";
import { FormEvent, useState } from "react";
import AuthShell from "@/components/AuthShell";
import { api, nextPage } from "@/lib/api";

export default function LoginPage() {
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const form = new FormData(e.currentTarget);
    setBusy(true);
    setError("");
    try {
      await api("/login", "POST", { email: form.get("email"), password: form.get("password") });
      window.location.assign(nextPage());
    } catch (problem) {
      setError((problem as Error).message);
      setBusy(false);
    }
  }

  return (
    <AuthShell title="Log in">
      <form onSubmit={submit}>
        <label htmlFor="email">Email</label>
        <input id="email" name="email" type="email" autoComplete="email" required />
        <label htmlFor="password">Password</label>
        <input id="password" name="password" type="password" autoComplete="current-password" required />
        {error && <p className="problem" role="alert">{error}</p>}
        <button className="confirm" disabled={busy}>{busy ? "Logging in…" : "Log in"}</button>
      </form>
      <p>New here? <a href="/signup" onClick={(e) => { e.preventDefault(); window.location.assign("/signup" + window.location.search); }}>Create an account</a></p>
    </AuthShell>
  );
}
