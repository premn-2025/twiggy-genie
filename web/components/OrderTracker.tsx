"use client";
// Follows one order. The statuses and times come from the API, which is asked every few seconds until the order ends.
import { useEffect, useState } from "react";
import Link from "next/link";
import { Check, X } from "lucide-react";
import { api, istTime, Order } from "@/lib/api";
import { isActive, useApp } from "@/lib/store";
import { Bill } from "./OrderReview";

const STAGES: [string, string][] = [
  ["PLACED", "Order placed"],
  ["ACCEPTED", "Accepted"],
  ["PREPARING", "Preparing your food"],
  ["OUT_FOR_DELIVERY", "Out for delivery"],
  ["DELIVERED", "Delivered"],
];
export const statusName = (status: string) => (status === "CANCELLED" ? "Cancelled" : STAGES.find(([s]) => s === status)?.[1] ?? status);

export default function OrderTracker({ order: first, full = false }: { order: Order; full?: boolean }) {
  const { orders, updateOrder } = useApp();
  const order = orders.find((o) => o.order_id === first.order_id) ?? first;
  const [asking, setAsking] = useState(false);
  const [problem, setProblem] = useState("");
  const active = isActive(order);
  const { order_id } = order;

  useEffect(() => {
    if (!active) return;
    const update = () => api<Order>(`/orders/${order_id}`).then((o) => { updateOrder(o); setProblem(""); }, () => setProblem("We can't reach the server. Trying again."));
    update();
    const timer = setInterval(update, 5000);
    return () => clearInterval(timer);
  }, [active, order_id, updateOrder]);

  async function cancel() {
    try {
      updateOrder(await api<Order>(`/orders/${order_id}/cancel`, "POST", {}));
    } catch (error) {
      setProblem((error as Error).message);
    }
    setAsking(false);
  }

  const cancelled = order.status === "CANCELLED";
  const reached = (status: string) => order.timeline.find((t) => t.status === status);
  const arrival = new Date(Date.parse(order.placed_at) + order.eta_min * 60000).toISOString();
  return (
    <section className={`tracker ${cancelled ? "off" : ""}`} aria-label={`Order ${order_id}`}>
      <header>
        <span className="tick" aria-hidden="true">{cancelled ? <X /> : <svg viewBox="0 0 24 24"><path d="m5 12.500 4.500 4.500L19 7.500" /></svg>}</span>
        <div>
          <h3 role="status">{statusName(order.status)}</h3>
          <p>Order {order_id} from {order.restaurant}</p>
        </div>
        {active && <p className="arrival"><small>Estimated arrival</small><b>{istTime(arrival)}</b></p>}
      </header>
      {!cancelled && (
        <ol className="stages">
          {STAGES.map(([status, name]) => {
            const at = reached(status);
            return (
              <li key={status} className={at ? "reached" : ""} aria-current={order.status === status ? "step" : undefined}>
                <i aria-hidden="true">{at && <Check />}</i><b>{name}</b><small>{at ? istTime(at.at) : ""}</small>
              </li>
            );
          })}
        </ol>
      )}
      {full && <Bill cart={order} photos />}
      {active && <p className="fine">This demo moves through the stages faster than a real delivery would.</p>}
      {problem && <p className="problem" role="alert">{problem}</p>}
      <footer>
        {!full && <Link href={`/orders/${order_id}`}>Order details</Link>}
        {["PLACED", "ACCEPTED"].includes(order.status) &&
          (asking ? (
            <span className="ask">Cancel this order? <button className="small danger" onClick={cancel}>Yes, cancel</button><button className="small" onClick={() => setAsking(false)}>Keep it</button></span>
          ) : <button className="link" onClick={() => setAsking(true)}>Cancel order</button>)}
      </footer>
    </section>
  );
}
