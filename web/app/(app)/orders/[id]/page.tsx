"use client";
import { use, useEffect, useState } from "react";
import Link from "next/link";
import { ArrowLeft } from "lucide-react";
import OrderTracker from "@/components/OrderTracker";
import { api, Order } from "@/lib/api";
import { useApp } from "@/lib/store";

export default function OrderPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = use(params);
  const { orders } = useApp();
  const known = orders.find((o) => String(o.order_id) === id);
  const [older, setOlder] = useState<Order | null>(null); // the list only holds the latest 20
  const [error, setError] = useState("");
  const missing = !known;
  useEffect(() => {
    if (missing) api<Order>(`/orders/${encodeURIComponent(id)}`).then(setOlder, () => setError("We couldn't find that order."));
  }, [id, missing]);
  const order = known ?? older;
  return (
    <div className="page narrow">
      <Link className="back" href="/orders"><ArrowLeft aria-hidden="true" />My orders</Link>
      {order ? <OrderTracker order={order} full /> : <p role="status">{error || "Finding your order"}</p>}
    </div>
  );
}
