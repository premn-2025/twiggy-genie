"use client";
import Link from "next/link";
import { ChevronRight, ReceiptText } from "lucide-react";
import FoodImage from "@/components/FoodImage";
import { statusName } from "@/components/OrderTracker";
import { Order, rupees } from "@/lib/api";
import { isActive, useApp } from "@/lib/store";

const day = (iso: string) => new Date(iso).toLocaleString("en-IN", { timeZone: "Asia/Kolkata", day: "numeric", month: "short", hour: "numeric", minute: "2-digit" }) + " IST";

function Row({ order }: { order: Order }) {
  return (
    <li>
      <Link href={`/orders/${order.order_id}`}>
        <span className="thumb"><FoodImage name={order.items[0].name} sizes="72px" /></span>
        <span className="what">
          <b>{order.restaurant}</b>
          <span>{order.items.map((i) => `${i.quantity} × ${i.name}`).join(", ")}</span>
          <small>Order {order.order_id}, {day(order.placed_at)}</small>
        </span>
        <span className="end"><b>{rupees(order.total)}</b><small className={`status ${order.status}`}>{statusName(order.status)}</small></span>
        <ChevronRight aria-hidden="true" />
      </Link>
    </li>
  );
}

export default function Orders() {
  const { orders } = useApp();
  const active = orders.filter(isActive);
  const past = orders.filter((o) => !isActive(o));
  return (
    <div className="page">
      <h1>My orders</h1>
      {orders.length === 0 && (
        <section className="blank">
          <span><ReceiptText aria-hidden="true" /></span>
          <h2>No orders yet</h2>
          <p>Your first one will show up here, with live status.</p>
          <Link className="button primary" href="/">Find something to eat</Link>
        </section>
      )}
      {active.length > 0 && <><h2>On the way</h2><ul className="orders">{active.map((o) => <Row key={o.order_id} order={o} />)}</ul></>}
      {past.length > 0 && <><h2>Earlier</h2><ul className="orders">{past.map((o) => <Row key={o.order_id} order={o} />)}</ul></>}
    </div>
  );
}
