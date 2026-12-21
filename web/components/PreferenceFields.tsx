"use client";
// The diet, allergy, delivery address and budget fields, shared by sign-up and the preferences page.
import { useState } from "react";
import { AREAS } from "@/lib/areas";
import { Profile } from "@/lib/api";

const DIETS = [
  ["veg", "Vegetarian", "No meat, fish or egg"],
  ["jain", "Jain", "Only dishes marked Jain"],
  ["eggetarian", "Veg and egg", "Egg is fine, no meat or fish"],
  ["nonveg", "Everything", "No diet limit"],
];
const ALLERGENS = [["peanut", "Peanut"], ["tree_nut", "Tree nuts"], ["dairy", "Dairy"], ["gluten", "Gluten"], ["egg", "Egg"], ["soy", "Soy"],
  ["shellfish", "Shellfish"], ["fish", "Fish"]];

export function PlaceAndBudget({ profile }: { profile?: Profile }) {
  const [city, setCity] = useState(profile?.city ?? "Bengaluru");
  return (
    <>
      <div className="pair">
        <div>
          <label htmlFor="city">City</label>
          <select id="city" name="city" value={city} onChange={(e) => setCity(e.target.value)}>{Object.keys(AREAS).map((c) => <option key={c}>{c}</option>)}</select>
        </div>
        <div>
          <label htmlFor="area">Area</label>
          <select key={city} id="area" name="area" defaultValue={(city === profile?.city && profile.area) || ""} aria-describedby="area-note">
            <option value="">Somewhere else</option>
            {AREAS[city].map((a) => <option key={a}>{a}</option>)}
          </select>
        </div>
      </div>
      <label htmlFor="address">Flat, street and landmark</label>
      <input id="address" name="address" maxLength={200} autoComplete="street-address" defaultValue={profile?.address} required={!profile} />
      <small id="area-note">Delivery times are worked out from the middle of your area, or of the city if it isn&apos;t listed. Your street address is never sent to an AI model.</small>
      <label htmlFor="budget">Usual budget for one order, ₹</label>
      <input id="budget" name="budget" type="number" inputMode="numeric" min={50} max={100000} defaultValue={profile?.budget ?? 500} required />
    </>
  );
}

export function DietField({ profile }: { profile?: Profile }) {
  return (
    <fieldset className="diets">
      <legend>What do you eat?</legend>
      {DIETS.map(([value, name, note]) => (
        <label key={value}>
          <input type="radio" name="diet" value={value} defaultChecked={value === (profile?.diet ?? "veg")} />
          <span><b>{name}</b><small>{note}</small></span>
        </label>
      ))}
    </fieldset>
  );
}

const NOTE = "Restaurants only declare the ones above, apart from fish. For anything else, we ask you to accept the risk before you can order.";

export function AllergyField({ profile, note = NOTE }: { profile?: Profile; note?: string }) {
  const known = ALLERGENS.map(([value]) => value);
  return (
    <>
      <fieldset className="allergies">
        <legend>Any allergies?</legend>
        {ALLERGENS.map(([value, name]) => (
          <label key={value}><input type="checkbox" name="allergens" value={value} defaultChecked={profile?.allergens.includes(value)} />{name}</label>
        ))}
      </fieldset>
      <label htmlFor="other">Something else? Separate with commas</label>
      <input id="other" name="other" maxLength={100} aria-describedby="other-note" defaultValue={profile?.allergens.filter((a) => !known.includes(a)).join(", ")} />
      <small id="other-note">{note}</small>
    </>
  );
}

export function readProfile(form: FormData): Profile {
  const other = String(form.get("other") ?? "").split(",").map((a) => a.trim()).filter(Boolean);
  return {
    city: String(form.get("city")),
    area: String(form.get("area") ?? "") || null,
    address: String(form.get("address") ?? "").trim(),
    budget: Number(form.get("budget")),
    diet: String(form.get("diet")),
    allergens: [...form.getAll("allergens").map(String), ...other],
  };
}
