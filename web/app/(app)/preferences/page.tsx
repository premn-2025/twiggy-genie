"use client";
import { FormEvent, useState } from "react";
import { Check } from "lucide-react";
import { AllergyField, DietField, PlaceAndBudget, readProfile } from "@/components/PreferenceFields";
import { useApp } from "@/lib/store";

export default function Preferences() {
  const { profile, saveProfile, cartBusy, busy, error, limits } = useApp();
  const [saved, setSaved] = useState(false);

  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    setSaved(await saveProfile(readProfile(new FormData(e.currentTarget))));
  }

  return (
    <div className="page narrow">
      <h1>Food preferences</h1>
      <p className="sub">Genie keeps to these in every search and every order. A change also cancels any order you haven&apos;t confirmed.</p>
      <form className="fields" onSubmit={submit} onChange={() => setSaved(false)}>
        <DietField profile={profile!} />
        <AllergyField profile={profile!} />
        <PlaceAndBudget profile={profile!} />
        {error && <p className="problem" role="alert">{error}</p>}
        <div className="save">
          <button className="primary" disabled={busy || cartBusy}>{cartBusy ? "Saving" : "Save preferences"}</button>
          {saved && <p role="status"><Check aria-hidden="true" />Saved{limits?.blocking.length ? ". Open your cart to see one allergy we can't check" : ""}</p>}
        </div>
      </form>
    </div>
  );
}
