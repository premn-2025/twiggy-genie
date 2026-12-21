"use client";
// The host checks the whole table's order and confirms it. If anybody changes anything, the server refuses the old check.
import { useState } from "react";
import { Check, ShieldCheck } from "lucide-react";
import { api, istTime, rupees } from "@/lib/api";
import { Table, TablePreview } from "@/lib/table";
import { Bill, useExpired } from "./OrderReview";
import type { Change } from "./TableRoom";

function Confirm({ preview, path, busy, change }: { preview: TablePreview; path: string; busy: boolean; change: Change }) {
  const [second, setSecond] = useState(false);
  const expired = useExpired(preview.expires_at);
  const total = rupees(preview.cart.total);

  function confirm() {
    if (preview.approval_reasons.length && !second) return setSecond(true);
    change(async () => {
      if (second) await api(`/approvals/${preview.confirmation_id}`, "POST", {}); // the separate yes to an amount above ₹2,000
      await api(`${path}/order`, "POST", { confirmation_id: preview.confirmation_id });
    });
  }

  if (expired) return <p className="sub">This check expired. Check the order again.</p>;
  return (
    <footer>
      {second && <p role="alert">Orders above ₹2,000 need a second yes. Place this one for {total}?</p>}
      <button className="primary wide" disabled={busy} onClick={confirm}>{second ? `Yes, pay ${total}` : `Confirm order · ${total}`}</button>
      <small>Valid until {istTime(preview.expires_at)}, or until someone changes a dish.</small>
    </footer>
  );
}

export default function TableCheckout({ table, path, busy, change }: { table: Table; path: string; busy: boolean; change: Change }) {
  const [preview, setPreview] = useState<TablePreview | null>(null);
  const check = () => change(async () => setPreview(await api<TablePreview>(`${path}/preview`, "POST", {})));
  if (!preview || preview.version !== table.version)
    return (
      <>
        {preview && <p className="sub" role="status">Something changed at the table, so check the order again.</p>}
        <button className="primary wide" disabled={busy} onClick={check}><ShieldCheck aria-hidden="true" />Check everyone&apos;s order</button>
      </>
    );
  return (
    <section className="review" aria-label="Review the table's order">
      <header><h3>Everyone&apos;s dishes fit</h3><p>{preview.cart.restaurant}, about {preview.cart.eta_min} min. Checked by code for each person.</p></header>
      <ul className="splits">
        {preview.people.map((person, i) => (
          <li key={i}><Check role="img" aria-label="Fits" /><span><b>{person.name}</b><small>{person.dishes.join(", ")}</small></span><b>{rupees(person.share)}</b></li>
        ))}
      </ul>
      {preview.without.length > 0 && <p className="sub">Without a dish: {preview.without.join(", ")}.</p>}
      <Bill cart={preview.cart} />
      <p className="fine">We check what restaurants declare. Kitchens can still have traces. The order is on your account, so collect the shares yourselves.</p>
      <Confirm key={preview.confirmation_id} preview={preview} path={path} busy={busy} change={change} />
    </section>
  );
}
