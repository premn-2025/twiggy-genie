// Shows the checks the API ran on this exact order. Every line comes from the receipt it returned, never from the model.
import { Check, Info, ShieldCheck, TriangleAlert } from "lucide-react";
import { Receipt, rupees, words } from "@/lib/api";

type Row = { state: "pass" | "warn" | "info"; label: string; result: string };

function rows(r: Receipt): Row[] {
  const unchecked = r.allergens_unchecked ?? [];
  const over = r.total - r.budget;
  const diets = [...new Set(r.diet)].filter((d) => d !== "nonveg");
  return [
    ...(diets.length
      ? diets.map((d): Row => ({ state: "pass", label: `${d[0].toUpperCase()}${d.slice(1)} diet`, result: "Every dish fits" }))
      : [{ state: "info", label: "Diet", result: "No diet limit set" } as Row]),
    ...r.allergens_checked.map((a): Row => ({ state: "pass", label: `No ${words([a])}`, result: "None declared" })),
    ...unchecked.map((a): Row => ({
      state: "warn",
      label: `No ${words([a])}`,
      result: a === "fish" ? "Never declared, so only veg dishes are allowed" : "Not checked. You accepted this risk",
    })),
    ...(r.allergens_checked.length + unchecked.length ? [] : [{ state: "info", label: "Allergies", result: "None given, so none checked" } as Row]),
    over > 0
      ? { state: "warn", label: "Budget", result: `${rupees(over)} over your ${rupees(r.budget)} limit` }
      : { state: "pass", label: "Budget", result: `Within ${rupees(r.budget)}` },
    r.eta_limit_min
      ? { state: "pass", label: "Delivery", result: `About ${r.eta_min} min, within your ${r.eta_limit_min}` }
      : { state: "info", label: "Delivery", result: `About ${r.eta_min} min, no time limit set` },
    ...(r.restaurant_open ? [{ state: "pass", label: "Restaurant", result: "Taking orders" } as Row] : []),
  ];
}

const ICONS = { pass: Check, warn: TriangleAlert, info: Info };
const SPOKEN = { pass: "Passed", warn: "Needs attention", info: "For information" };

export default function SafetyReceipt({ receipt }: { receipt: Receipt }) {
  const list = rows(receipt);
  const warnings = list.filter((r) => r.state === "warn").length;
  return (
    <section className={warnings ? "receipt warned" : "receipt"} aria-label="Safety receipt">
      <header>
        <span className="seal">{warnings ? <TriangleAlert aria-hidden="true" /> : <ShieldCheck aria-hidden="true" />}</span>
        <div>
          <h4>{warnings ? "Checked, with a note for you" : "Your order, verified"}</h4>
          <p>Checked by code, not by AI</p>
        </div>
      </header>
      <ul>
        {list.map((row, i) => {
          const Icon = ICONS[row.state];
          return (
            <li key={i} className={row.state} style={{ "--i": i } as React.CSSProperties}>
              <Icon role="img" aria-label={SPOKEN[row.state]} />
              <b>{row.label}</b>
              <span>{row.result}</span>
            </li>
          );
        })}
      </ul>
      <footer>We check what restaurants declare. Kitchens can still have traces, so ask the restaurant if your allergy is severe.</footer>
    </section>
  );
}
