"use client";
// Outside assistants send people here when an order is over budget or above ₹2,000.
// It needs the web login, so an assistant's token can never approve its own order.
import { use, useEffect, useState } from "react";
import { api, ApiError, Card, istTime, rupees } from "@/lib/api";

type Preview = { cart: Card["cart"]; receipt: Card["receipt"]; reasons: string[]; approved: boolean; expires_at: string };

export default function ApprovePage({ params }: { params: Promise<{ id: string }> }) {
  const path = `/approvals/${encodeURIComponent(use(params).id)}`;
  const [preview, setPreview] = useState<Preview | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    api<Preview>(path).then(setPreview).catch((problem) => {
      if (problem instanceof ApiError && problem.status === 401)
        window.location.replace("/login?next=" + encodeURIComponent(window.location.pathname));
      else setError(problem.message);
    });
  }, [path]);

  async function approve() {
    setBusy(true);
    try {
      await api(path, "POST", {});
      setPreview((old) => old && { ...old, approved: true });
    } catch (problem) {
      setError((problem as Error).message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <main className="approve">
      <h1>Approve this order</h1>
      {error && <p className="problem" role="alert">{error}</p>}
      {!preview && !error && <p>Loading the order…</p>}
      {preview && (
        <section className="card">
          <h3>{preview.cart.restaurant}</h3>
          <ul className="lines">
            {preview.cart.items.map((i) => (
              <li key={i.dish_id}><span>{i.quantity} × {i.name}</span><span>{rupees(i.price * i.quantity)}</span></li>
            ))}
            <li className="total"><span>Total</span><span>{rupees(preview.cart.total)}</span></li>
          </ul>
          <p>{preview.receipt.allergen_note}</p>
          {preview.reasons.includes("over_budget") && <p className="over">This is over the {rupees(preview.receipt.budget)} limit.</p>}
          {preview.reasons.includes("high_value") && <p className="over">Orders above ₹2,000 need your own approval.</p>}
          {preview.approved ? (
            <p><b>Approved.</b> Go back to your assistant and tell it to place the order before {istTime(preview.expires_at)}.</p>
          ) : (
            <>
              <button className="confirm" onClick={approve} disabled={busy}>Approve {rupees(preview.cart.total)}</button>
              <small>Valid until {istTime(preview.expires_at)}. This does not place the order by itself.</small>
            </>
          )}
        </section>
      )}
    </main>
  );
}
