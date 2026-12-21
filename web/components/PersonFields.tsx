// One person's limits at a Safe Table: diet, allergies and the most they will pay.
import { AllergyField, DietField, readProfile } from "./PreferenceFields";

type Limits = { diet: string; allergens: string[]; budget: number };

export default function PersonFields({ limits }: { limits?: Limits }) {
  const profile = limits && { ...limits, city: "" };
  return (
    <>
      <DietField profile={profile} />
      <AllergyField profile={profile} note="Restaurants only declare the ones above, apart from fish. If you are allergic to anything else, we can't keep you safe at a shared table." />
      <label htmlFor="budget">The most you will pay, ₹</label>
      <input id="budget" name="budget" type="number" inputMode="numeric" min={50} max={100000} defaultValue={limits?.budget ?? 400} required />
    </>
  );
}

export function readPerson(form: FormData): Limits {
  const { diet, allergens, budget } = readProfile(form);
  return { diet, allergens, budget };
}
