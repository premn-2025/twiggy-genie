// Shows the checks the API ran on this exact order. Every line, tick and warning is the API's own; nothing is worked out here.
import { Check, Info, ShieldCheck, TriangleAlert, X } from "lucide-react";
import { Receipt } from "@/lib/api";

const ICONS = { pass: Check, warn: TriangleAlert, fail: X, info: Info };
const SPOKEN = { pass: "Passed", warn: "Needs attention", fail: "Failed", info: "For information" };

export default function SafetyReceipt({ receipt, title = "Your order, verified" }: { receipt: Pick<Receipt, "checks">; title?: string }) {
  const list = receipt.checks ?? [];
  if (!list.length) return null; // a preview saved before the API sent its checks
  const warnings = list.filter((r) => r.state === "warn" || r.state === "fail").length;
  return (
    <section className={warnings ? "receipt warned" : "receipt"} aria-label="Safety receipt">
      <header>
        <span className="seal">{warnings ? <TriangleAlert aria-hidden="true" /> : <ShieldCheck aria-hidden="true" />}</span>
        <div>
          <h4>{warnings ? "Checked, with a note for you" : title}</h4>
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
