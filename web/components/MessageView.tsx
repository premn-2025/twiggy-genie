// One chat message, with its tool trace, confirmation card and placed order.
import { Card, istTime, Message, Order, rupees, Step, Waiting } from "@/lib/api";

const TOOL_NAMES: Record<string, [string, string]> = {
  search_restaurants: ["Searching dishes", "Searched dishes"],
  get_menu: ["Reading the menu", "Read the menu"],
  add_to_cart: ["Changing the cart", "Changed the cart"],
  view_cart: ["Checking the cart", "Checked the cart"],
  preview_order: ["Checking the order is safe", "Checked the order"],
  place_order: ["Placing the order", "Placed the order"],
  track_order: ["Tracking the order", "Tracked the order"],
  cancel_order: ["Cancelling the order", "Cancelled the order"],
};

function ToolStep({ step }: { step: Step }) {
  const [doing, did] = TOOL_NAMES[step.name] ?? [step.name, step.name];
  const state = step.ok === null ? "running" : step.ok ? "ok" : "refused";
  return (
    <li className={state}>
      <details>
        <summary>
          <b>{step.ok === null ? doing : step.ok ? did : `${doing}: refused`}</b> <span>{step.summary}</span>
        </summary>
        <code>{step.name}({JSON.stringify(step.args)})</code>
      </details>
    </li>
  );
}

function ConfirmCard({ card, waiting, onConfirm }: { card: Card; waiting: Waiting; onConfirm: (id: string) => void }) {
  const { cart, receipt } = card;
  const open = waiting?.id === card.confirmation_id;
  return (
    <section className={open ? "card" : "card old"} aria-label="Order preview">
      <h3>{cart.restaurant}</h3>
      <ul className="lines">
        {cart.items.map((i) => (
          <li key={i.dish_id}><span>{i.quantity} × {i.name}</span><span>{rupees(i.price * i.quantity)}</span></li>
        ))}
        {cart.delivery_fee > 0 && <li><span>Delivery</span><span>{rupees(cart.delivery_fee)}</span></li>}
        <li className="total"><span>Total</span><span>{rupees(cart.total)}</span></li>
      </ul>
      <dl>
        <dt>Arrives in</dt>
        <dd>about {receipt.eta_min} min{receipt.eta_limit_min ? `, your limit is ${receipt.eta_limit_min}` : ""}</dd>
        <dt>Diet</dt>
        <dd>fits {receipt.diet.join(" and ")}</dd>
        <dt>Allergies</dt>
        <dd>{receipt.allergen_note}</dd>
        <dt>Budget</dt>
        <dd className={cart.over_budget ? "over" : ""}>{cart.over_budget ? "over" : "within"} {rupees(receipt.budget)}</dd>
      </dl>
      {open && (
        <>
          <button className="confirm" onClick={() => onConfirm(card.confirmation_id)}>
            Place order for {rupees(cart.total)}
          </button>
          <small>Valid until {istTime(card.expires_at)}</small>
        </>
      )}
    </section>
  );
}

function PlacedOrder({ order }: { order: Order }) {
  return (
    <section className="placed">
      <h3>Order {order.order_id} is placed</h3>
      <p>{order.restaurant}, {rupees(order.total)}. Placed at {istTime(order.placed_at)}, arriving in about {order.eta_min} minutes.</p>
    </section>
  );
}

type Props = { message: Message; writing: boolean; waiting: Waiting; onConfirm: (id: string) => void };

export default function MessageView({ message, writing, waiting, onConfirm }: Props) {
  if (message.role === "user") return <p className="mine">{message.text}</p>;
  return (
    <article className="genie">
      {!!message.tools?.length && <ol className="trace" aria-label="What Genie did">{message.tools.map((step, i) => <ToolStep key={i} step={step} />)}</ol>}
      {message.text && <p className="said">{message.text}</p>}
      {writing && !message.text && <p className="thinking">Genie is thinking…</p>}
      {message.card && <ConfirmCard card={message.card} waiting={waiting} onConfirm={onConfirm} />}
      {message.order && <PlacedOrder order={message.order} />}
    </article>
  );
}
