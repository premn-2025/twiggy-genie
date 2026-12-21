"use client";
// The live cart with the limits that apply to it. Every button changes the real cart on the server.
import { useEffect, useRef } from "react";
import Link from "next/link";
import { Clock, Leaf, Minus, Plus, ShieldAlert, ShoppingBag, Trash2, TriangleAlert, Wallet, X } from "lucide-react";
import { rupees, words } from "@/lib/api";
import { useApp } from "@/lib/store";
import FoodImage from "./FoodImage";

export default function CartPanel({ onClose }: { onClose: () => void }) {
  const { cart, limits, rules, profile, busy, cartBusy, waiting, send, setQuantity, clearLimits, acceptRisk } = useApp();
  if (!cart || !limits || !profile) return null;
  const locked = busy || cartBusy;
  const { diet, allergens, budget } = rules;
  const fromChat = Boolean(limits.diet || limits.allergens.length || limits.max_total !== null || limits.max_eta_min !== null);
  const used = budget ? Math.min(100, (cart.total / budget) * 100) : 100;

  return (
    <div className="cart">
      <header>
        <h2>Your cart</h2>
        <button className="icon" onClick={onClose} aria-label="Close cart"><X aria-hidden="true" /></button>
      </header>

      {limits.blocking.length > 0 && (
        <section className="risk">
          <h3><ShieldAlert aria-hidden="true" />We can&apos;t check for {words(limits.blocking)}</h3>
          <p>Restaurants don&apos;t declare it, so any dish could contain it. Ordering is paused.</p>
          <button className="small" disabled={locked} onClick={() => acceptRisk(limits.blocking)}>I understand the risk, let me order</button>
        </section>
      )}

      {cart.items.length === 0 ? (
        <section className="empty">
          <span><ShoppingBag aria-hidden="true" /></span>
          <h3>Nothing here yet</h3>
          <p>Tell Genie what you feel like, or add a dish you see.</p>
        </section>
      ) : (
        <section className="items" aria-busy={cartBusy}>
          <h3>{cart.restaurant}</h3>
          <ul>
            {cart.items.map((i) => (
              <li key={i.dish_id}>
                <span className="thumb"><FoodImage name={i.name} sizes="56px" /></span>
                <div>
                  <b>{i.name}</b>
                  <span className="quantity">
                    <button disabled={locked} onClick={() => setQuantity(i.dish_id, i.quantity - 1)} aria-label={i.quantity === 1 ? `Remove ${i.name}` : `One less ${i.name}`}>
                      {i.quantity === 1 ? <Trash2 aria-hidden="true" /> : <Minus aria-hidden="true" />}
                    </button>
                    <span aria-live="polite">{i.quantity}</span>
                    <button disabled={locked || i.quantity >= 20} onClick={() => setQuantity(i.dish_id, i.quantity + 1)} aria-label={`One more ${i.name}`}><Plus aria-hidden="true" /></button>
                  </span>
                </div>
                <span>{rupees(i.price * i.quantity)}</span>
              </li>
            ))}
          </ul>
          <dl>
            <dt>Subtotal</dt><dd>{rupees(cart.subtotal)}</dd>
            <dt>Delivery fee</dt><dd>{cart.delivery_fee ? rupees(cart.delivery_fee) : "Free"}</dd>
            <dt className="total">Total</dt><dd className="total">{rupees(cart.total)}</dd>
          </dl>
          <div className={cart.total > budget ? "budget over" : "budget"}>
            <div role="img" aria-label={`${rupees(cart.total)} of your ${rupees(budget)} limit`}><i style={{ width: `${used}%` }} /></div>
            <p>{cart.total > budget ? <><TriangleAlert aria-hidden="true" />{rupees(cart.total - budget)} over your limit</> : `${rupees(budget - cart.total)} left of ${rupees(budget)}`}</p>
          </div>
          <p className="eta"><Clock aria-hidden="true" />About {cart.eta_min} min to {profile.city}</p>
          {!waiting && <button className="primary wide" disabled={locked} onClick={() => { onClose(); send({ review: true }, "Review my order"); }}>Review order</button>}
        </section>
      )}

      <section className="rules">
        <h3>Your rules</h3>
        <ul>
          <li><Leaf aria-hidden="true" />{diet === "nonveg" ? "Eats everything" : `${diet[0].toUpperCase()}${diet.slice(1)} only`}</li>
          <li><ShieldAlert aria-hidden="true" />{allergens.length ? `No ${words(allergens)}` : "No allergies given"}</li>
          <li><Wallet aria-hidden="true" />Up to {rupees(budget)}</li>
          <li><Clock aria-hidden="true" />{rules.max_eta_min ? `Within ${rules.max_eta_min} min` : "Any delivery time"}</li>
        </ul>
        <p>
          {fromChat && <button className="link" disabled={locked} onClick={clearLimits}>Clear what I said in chat</button>}
          <Link href="/preferences" onClick={onClose}>Edit preferences</Link>
        </p>
      </section>
    </div>
  );
}

/** The cart as a side drawer, or a bottom sheet on a phone. The browser's own dialog keeps focus inside and closes on Escape. */
export function CartSheet({ open, onClose }: { open: boolean; onClose: () => void }) {
  const dialog = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    if (open) dialog.current?.showModal();
    else dialog.current?.close();
  }, [open]);
  return (
    <dialog ref={dialog} className="sheet" aria-label="Your cart" onClose={onClose} onClick={(e) => e.target === dialog.current && onClose()}>
      {open && <CartPanel onClose={onClose} />}
    </dialog>
  );
}
