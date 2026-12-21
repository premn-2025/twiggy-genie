"use client";
import { FormEvent, useState } from "react";
import AuthShell from "@/components/AuthShell";
import { api, nextPage } from "@/lib/api";

const CITIES = ["Bengaluru", "Chennai", "Delhi", "Hyderabad", "Mumbai", "Pune"];
const DIETS = [["veg", "Vegetarian"], ["jain", "Jain"], ["eggetarian", "Veg and egg"], ["nonveg", "Everything"]];
const ALLERGENS = [["peanut", "Peanut"], ["tree_nut", "Tree nuts"], ["dairy", "Dairy"], ["gluten", "Gluten"], ["egg", "Egg"],
  ["soy", "Soy"], ["shellfish", "Shellfish"], ["fish", "Fish"]];

export default function SignupPage() {
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const form = new FormData(e.currentTarget);
    const other = String(form.get("other")).split(",").map((a) => a.trim()).filter(Boolean);
    setBusy(true);
    setError("");
    try {
      await api("/signup", "POST", {
        email: form.get("email"),
        password: form.get("password"),
        city: form.get("city"),
        diet: form.get("diet"),
        allergens: [...form.getAll("allergens"), ...other],
        budget: Number(form.get("budget")),
      });
      window.location.assign(nextPage());
    } catch (problem) {
      setError((problem as Error).message);
      setBusy(false);
    }
  }

  return (
    <AuthShell title="Create your account">
      <form onSubmit={submit}>
        <label htmlFor="email">Email</label>
        <input id="email" name="email" type="email" autoComplete="email" required />
        <label htmlFor="password">Password, at least 8 characters</label>
        <input id="password" name="password" type="password" autoComplete="new-password" minLength={8} required />
        <div className="pair">
          <div>
            <label htmlFor="city">City</label>
            <select id="city" name="city">{CITIES.map((c) => <option key={c}>{c}</option>)}</select>
          </div>
          <div>
            <label htmlFor="budget">Usual budget, ₹</label>
            <input id="budget" name="budget" type="number" min={50} max={100000} defaultValue={500} required />
          </div>
        </div>
        <fieldset>
          <legend>What do you eat?</legend>
          {DIETS.map(([value, name]) => (
            <label key={value} className="pick"><input type="radio" name="diet" value={value} defaultChecked={value === "veg"} />{name}</label>
          ))}
        </fieldset>
        <fieldset>
          <legend>Any allergies?</legend>
          {ALLERGENS.map(([value, name]) => (
            <label key={value} className="pick"><input type="checkbox" name="allergens" value={value} />{name}</label>
          ))}
        </fieldset>
        <label htmlFor="other">Other allergies, separated by commas</label>
        <input id="other" name="other" aria-describedby="other-note" maxLength={100} />
        <small id="other-note">Restaurants only declare the ones above, so we may ask you to accept the risk before ordering.</small>
        {error && <p className="problem" role="alert">{error}</p>}
        <button className="confirm" disabled={busy}>{busy ? "Creating…" : "Create account"}</button>
      </form>
      <p>Already have one? <a href="/login" onClick={(e) => { e.preventDefault(); window.location.assign("/login" + window.location.search); }}>Log in</a></p>
    </AuthShell>
  );
}
