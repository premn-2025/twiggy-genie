"use client";
// Outside assistants send people here when an order is over budget or above ₹2,000.
// It needs the web login, so an assistant's token can never approve its own order.
import { use, useEffect, useState } from "react";
import { CircleCheck, Store } from "lucide-react";
import { Logo } from "@/components/Brand";
import { Bill } from "@/components/OrderReview";
import SafetyReceipt from "@/components/SafetyReceipt";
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
      <Logo />
      <h1>Approve this order</h1>
      <p className="sub">An assistant you connected wants to place it for you.</p>
      {error && <p className="problem" role="alert">{error}</p>}
      {!preview && !error && <p role="status">Loading the order</p>}
      {preview && (
        <section className="review">
          <header><h3>Review the order</h3><p><span><Store aria-hidden="true" />{preview.cart.restaurant}</span></p></header>
          <Bill cart={preview.cart} photos />
          <SafetyReceipt receipt={preview.receipt} />
          <footer>
            {preview.approved ? (
              <p className="approved" role="status"><CircleCheck aria-hidden="true" /><span><b>Approved.</b> Tell your assistant to place the order before {istTime(preview.expires_at)}.</span></p>
            ) : (
              <>
                {preview.reasons.includes("high_value") && <p>Orders above ₹2,000 always need your own approval.</p>}
                <button className="primary wide" onClick={approve} disabled={busy}>Approve {rupees(preview.cart.total)}</button>
                <small>Valid until {istTime(preview.expires_at)}. This does not place the order by itself.</small>
              </>
            )}
          </footer>
        </section>
      )}
    </main>
  );
}
