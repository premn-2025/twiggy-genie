// The live cart, and the limits Genie remembers from the chat. On a phone it folds into one line.
import { useEffect, useState } from "react";
import { Cart, Limits, rupees } from "@/lib/api";

type Props = { cart: Cart | null; limits: Limits | null; busy: boolean; onReset: () => void; onAccept: (allergens: string[]) => void };

function limitNames(limits: Limits) {
  return [
    limits.diet && `${limits.diet} only`,
    ...limits.allergens.map((a) => `no ${a.replace("_", " ")}`),
    limits.max_total !== null && `up to ${rupees(limits.max_total)}`,
    limits.max_eta_min !== null && `within ${limits.max_eta_min} min`,
  ].filter((name): name is string => Boolean(name));
}

export default function CartPanel({ cart, limits, busy, onReset, onAccept }: Props) {
  const [open, setOpen] = useState(true);
  useEffect(() => setOpen(window.innerWidth > 860), []); // on a phone, leave the room to the chat
  const names = limits ? limitNames(limits) : [];
  const count = cart?.items.reduce((sum, i) => sum + i.quantity, 0) ?? 0;
  return (
    <aside className="cart">
      <details open={open} onToggle={(e) => setOpen(e.currentTarget.open)}>
        <summary>
          <h2>Your cart</h2>
          <span>{count ? `${count} ${count === 1 ? "item" : "items"}, ${rupees(cart!.total)}` : "Empty"}</span>
        </summary>
        <div className="bill">
          {cart && count > 0 ? (
            <>
              <h3>{cart.restaurant}</h3>
              <ul className="lines">
                {cart.items.map((i) => (
                  <li key={i.dish_id}><span>{i.quantity} × {i.name}</span><span>{rupees(i.price * i.quantity)}</span></li>
                ))}
                {cart.delivery_fee > 0 && <li><span>Delivery</span><span>{rupees(cart.delivery_fee)}</span></li>}
                <li className="total"><span>Total</span><span>{rupees(cart.total)}</span></li>
              </ul>
              <p>About {cart.eta_min} minutes to you.</p>
              {cart.over_budget && <p className="over">This is over your {rupees(cart.budget)} limit.</p>}
            </>
          ) : (
            <p>Dishes appear here as Genie adds them.</p>
          )}
        </div>

        {names.length > 0 && (
          <section className="limits">
            <h3>From this chat</h3>
            <ul>{names.map((name) => <li key={name}>{name}</li>)}</ul>
            <button onClick={onReset} disabled={busy}>Clear these limits</button>
          </section>
        )}
      </details>
      {!!limits?.blocking.length && (
        <section className="warning">
          <h3>We can&apos;t check for {limits.blocking.join(", ")}</h3>
          <p>Restaurants don&apos;t tell us about this allergen, so any dish could contain it. Ordering is paused.</p>
          <button onClick={() => onAccept(limits.blocking)} disabled={busy}>I understand the risk, let me order</button>
        </section>
      )}
    </aside>
  );
}
