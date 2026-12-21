"use client";
import { FormEvent, useState } from "react";
import { Check } from "lucide-react";
import { api } from "@/lib/api";
import PasswordField from "./PasswordField";

export default function ChangePassword() {
  const [done, setDone] = useState(0); // goes up after each change, which also empties the form
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState("");

  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const form = new FormData(e.currentTarget);
    setBusy(true);
    setProblem("");
    try {
      await api("/password", "POST", { current_password: form.get("current"), new_password: form.get("new") });
      setDone(done + 1);
    } catch (error) {
      setProblem((error as Error).message);
    }
    setBusy(false);
  }

  return (
    <details>
      <summary>Change password</summary>
      <form key={done} className="fields" onSubmit={submit}>
        <PasswordField id="current" label="Current password" />
        <PasswordField id="new" label="New password" isNew />
        <p className="fine">This logs you out on other devices and disconnects your assistants.</p>
        {problem && <p className="problem" role="alert">{problem}</p>}
        <div className="save">
          <button className="primary" disabled={busy}>{busy ? "Changing" : "Change password"}</button>
          {done > 0 && !problem && <p role="status"><Check aria-hidden="true" />Password changed</p>}
        </div>
      </form>
    </details>
  );
}
