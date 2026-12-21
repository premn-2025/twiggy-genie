"use client";
// Start a Safe Table, or go back to one that is still open.
import { FormEvent, useEffect, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { ArrowRight } from "lucide-react";
import { api, placeName, rupees, words } from "@/lib/api";
import { useApp } from "@/lib/store";

export default function StartTable() {
  const { profile } = useApp();
  const router = useRouter();
  const [open, setOpen] = useState<{ id: string; name: string }[]>([]);
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState("");
  useEffect(() => {
    api<typeof open>("/tables").then(setOpen, () => {}); // only a shortcut, so the form still works without it
  }, []);

  async function start(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const form = new FormData(e.currentTarget);
    setBusy(true);
    setProblem("");
    try {
      const minutes = Number(form.get("minutes"));
      const { id } = await api<{ id: string }>("/tables", "POST", { name: String(form.get("table")).trim(), host_name: String(form.get("host")).trim(), max_eta_min: minutes || null });
      router.push(`/t/${id}`);
    } catch (error) {
      setProblem((error as Error).message);
      setBusy(false);
    }
  }

  const { diet, allergens, budget } = profile!;
  return (
    <div className="page narrow">
      <h1>Safe Table</h1>
      <p className="sub">Order together from one restaurant. Everyone gives their own diet, allergies and limit, and every dish is checked for the person who eats it.</p>
      {open.map((table) => <Link key={table.id} className="activeOrder" href={`/t/${table.id}`}><i aria-hidden="true" /><span>Back to <b>{table.name}</b></span><ArrowRight aria-hidden="true" /></Link>)}
      <form className="fields" onSubmit={start}>
        <label htmlFor="table">What are you calling it?</label>
        <input id="table" name="table" maxLength={40} required placeholder="Friday team lunch" />
        <label htmlFor="host">Your name, as your friends will see it</label>
        <input id="host" name="host" maxLength={24} required autoComplete="given-name" />
        <label htmlFor="minutes">How soon should it arrive?</label>
        <select id="minutes" name="minutes" defaultValue="0">
          <option value="0">Any time</option><option value="30">Within 30 minutes</option><option value="45">Within 45 minutes</option><option value="60">Within 60 minutes</option>
        </select>
        <p className="fine">
          Delivery is to {placeName(profile!)}. Your saved limits apply to your own dishes: {diet === "nonveg" ? "eats everything" : diet}, {allergens.length ? `no ${words(allergens)}` : "no allergies"}, up to {rupees(budget)}. You can change them at the table.
        </p>
        {problem && <p className="problem" role="alert">{problem}</p>}
        <button className="primary wide" disabled={busy}>{busy ? "Setting the table" : "Start the table"}</button>
      </form>
    </div>
  );
}
