"use client";
import { useEffect, useState } from "react";
import { Clock, MapPin, Pencil, Store } from "lucide-react";
import { Card, istTime, placeName, rupees, Waiting } from "@/lib/api";
import { useApp } from "@/lib/store";
import FoodImage from "./FoodImage";
import SafetyReceipt from "./SafetyReceipt";

export function Bill({ cart, photos = false }: { cart: Pick<Card["cart"], "items" | "total"> & { delivery_fee?: number; subtotal?: number }; photos?: boolean }) {
  return (
    <ul className="bill">
      {cart.items.map((i) => (
        <li key={i.dish_id}>
          {photos && <span className="thumb"><FoodImage name={i.name} sizes="48px" /></span>}
          <span className="what"><b>{i.name}</b><small>{i.quantity} × {rupees(i.price)}</small></span>
          <span>{rupees(i.price * i.quantity)}</span>
        </li>
      ))}
      {cart.delivery_fee !== undefined && <li className="sum"><span className="what">Delivery fee</span><span>{cart.delivery_fee ? rupees(cart.delivery_fee) : "Free"}</span></li>}
      <li className="total"><span className="what">Total</span><span>{rupees(cart.total)}</span></li>
    </ul>
  );
}

/** True once the time has passed. Re-renders at that moment. */
export function useExpired(at: string) {
  const [expired, setExpired] = useState(() => Date.parse(at) <= Date.now());
  useEffect(() => {
    const left = Date.parse(at) - Date.now();
    setExpired(left <= 0);
    if (left <= 0) return;
    const timer = setTimeout(() => setExpired(true), left);
    return () => clearTimeout(timer);
  }, [at]);
  return expired;
}

export default function OrderReview({ card, waiting, done, onEdit }: { card: Card; waiting: Waiting; done: boolean; onEdit: () => void }) {
  const { send, busy, profile } = useApp();
  const expired = useExpired(card.expires_at);
  const current = waiting?.id === card.confirmation_id;
  if (!current && !busy) return <p className="oldCard">{card.cart.restaurant}, {rupees(card.cart.total)}: {done ? "this preview was used" : "this preview is no longer current"}</p>;
  return (
    <section className="review" aria-label="Review your order">
      <header>
        <h3>Review your order</h3>
        <p><span><Store aria-hidden="true" />{card.cart.restaurant}</span><span><Clock aria-hidden="true" />About {card.receipt.eta_min} min</span><span><MapPin aria-hidden="true" />To {[profile!.address, placeName(profile!)].filter(Boolean).join(", ")}</span></p>
      </header>
      <Bill cart={card.cart} photos />
      <SafetyReceipt receipt={card.receipt} />
      {current && !waiting.second_yes && (
        <footer>
          {expired ? (
            <button className="primary wide" disabled={busy} onClick={() => send({ review: true }, "Review my order")}>This preview expired. Check again</button>
          ) : (
            <button className="primary wide" disabled={busy} onClick={() => send({ confirm: card.confirmation_id }, "Yes, place it")}>Confirm order · {rupees(card.cart.total)}</button>
          )}
          <div>
            <button className="link" onClick={onEdit}><Pencil aria-hidden="true" />Edit order</button>
            {!expired && <small>Valid until {istTime(card.expires_at)}</small>}
          </div>
        </footer>
      )}
    </section>
  );
}

/** The separate second yes for an order over budget or above ₹2,000. */
export function SecondYes({ card }: { card: Card }) {
  const { send, busy } = useApp();
  if (useExpired(card.expires_at)) return <button className="primary" disabled={busy} onClick={() => send({ review: true }, "Review my order")}>This preview expired. Check again</button>;
  return (
    <section className="second">
      <button className="primary wide" disabled={busy} onClick={() => send({ confirm: card.confirmation_id }, "Yes, place it")}>Yes, pay {rupees(card.cart.total)}</button>
    </section>
  );
}
