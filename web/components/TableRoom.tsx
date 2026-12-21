"use client";
// Inside a Safe Table. Every check, share and status shown here was worked out by the server.
import { FormEvent, useEffect, useState } from "react";
import Link from "next/link";
import { Ban, Check, Copy, Minus, Plus, Share2, Star, TriangleAlert, Users, X } from "lucide-react";
import { api, istTime, rupees } from "@/lib/api";
import { Choice, MenuDish, Person, Table } from "@/lib/table";
import { Mark } from "./Brand";
import { DietMark } from "./DishCard";
import FoodImage from "./FoodImage";
import PersonFields, { readPerson } from "./PersonFields";
import SafetyReceipt from "./SafetyReceipt";
import TableCheckout from "./TableCheckout";
import { statusName } from "./OrderTracker";

export type Change = (work: () => Promise<unknown>) => Promise<boolean>;
type Props = { table: Table; path: string; busy: boolean; change: Change };

/** What the others may know about a person: fine, not fine, or still choosing. Never why. */
function state(person: Person): ["good" | "bad" | "wait", string] {
  if (!person.ok) return ["bad", "Needs a change"];
  if (person.has_dish) return ["good", "Dishes fit"];
  return person.can_eat_here ? ["wait", "Choosing"] : ["bad", "Nothing fits here"];
}

function Invite({ table }: { table: Table }) {
  const [copied, setCopied] = useState("");
  const link = `${window.location.origin}/t/${table.id}`;
  const copy = () => navigator.clipboard.writeText(link).then(() => setCopied("Copied"), () => setCopied("Select the link to copy it"));
  return (
    <section className="block invite">
      <h2>Invite your friends</h2>
      <p className="sub">They open the link and give their own limits. No account needed. {table.seats_left} {table.seats_left === 1 ? "seat" : "seats"} left, open until {istTime(table.expires_at)}.</p>
      <input readOnly value={link} aria-label="Invite link" onFocus={(e) => e.target.select()} />
      <div className="row">
        <button onClick={copy}>{copied === "Copied" ? <Check aria-hidden="true" /> : <Copy aria-hidden="true" />}{copied || "Copy link"}</button>
        {"share" in navigator && <button onClick={() => navigator.share({ title: table.name, url: link }).catch(() => {})}><Share2 aria-hidden="true" />Share</button>}
      </div>
    </section>
  );
}

function People({ table, path, busy, change }: Props) {
  return (
    <ul className="people">
      {table.members.map((person) => {
        const [kind, words] = state(person);
        return (
          <li key={person.id}>
            <span className="face" aria-hidden="true">{person.name[0]?.toUpperCase()}</span>
            <span className="who"><b>{person.name}</b>{person.id === table.me.id ? " (you)" : person.is_host ? " (host)" : ""}<small className={kind}>{words}</small></span>
            <b>{rupees(person.share)}</b>
            {table.me.is_host && !person.is_host && !table.ordered && (
              <button className="icon" disabled={busy} aria-label={`Remove ${person.name}`} onClick={() => window.confirm(`Remove ${person.name} and their dishes?`) && change(() => api(`${path}/members/${person.id}`, "DELETE"))}><X aria-hidden="true" /></button>
            )}
          </li>
        );
      })}
    </ul>
  );
}

/** The host chooses a place. The server only lists restaurants where everyone at the table has something to eat. */
function Restaurants({ table, path, busy, change }: Props) {
  const [found, setFound] = useState<{ restaurants: Choice[]; total: number; message: string } | null>(null);
  const [open, setOpen] = useState(!table.restaurant);
  const people = table.members.length;
  useEffect(() => {
    if (open) api<typeof found>(`${path}/restaurants`).then(setFound, () => setFound(null));
  }, [open, path, table.version]);

  async function choose(choice: Choice) {
    const replace = table.items.length > 0;
    if (replace && !window.confirm("Changing the restaurant removes everyone's dishes. Change it?")) return;
    if (await change(() => api(`${path}/restaurant`, "POST", { restaurant_id: choice.restaurant_id, replace }))) setOpen(false);
  }

  if (!open) return <button className="link" onClick={() => setOpen(true)}>Change restaurant</button>;
  return (
    <section className="block">
      <h2>{table.restaurant ? "Change the restaurant" : "Choose a restaurant"}</h2>
      {!found && <p role="status" className="sub">Checking every open restaurant for {people} {people === 1 ? "person" : "people"}</p>}
      {found?.message && <p className="problem">{found.message}</p>}
      {found && found.restaurants.length > 0 && (
        <>
          <p className="sub">{found.total} {found.total === 1 ? "place has" : "places have"} at least one dish for everyone here now. It is best to wait until everybody has joined.</p>
          <ul className="choices">
            {found.restaurants.map((r) => (
              <li key={r.restaurant_id}>
                <span><b>{r.name}</b><small>{r.cuisines.join(", ")} · {r.rating} rated · at least {r.fewest_options} {r.fewest_options === 1 ? "dish" : "dishes"} each</small></span>
                <button className="small" disabled={busy || r.restaurant_id === table.restaurant?.restaurant_id} onClick={() => choose(r)}>{r.restaurant_id === table.restaurant?.restaurant_id ? "Chosen" : "Choose"}</button>
              </li>
            ))}
          </ul>
        </>
      )}
    </section>
  );
}

function Menu({ table, path, busy, change }: Props) {
  const [dishes, setDishes] = useState<MenuDish[] | null>(null);
  const [all, setAll] = useState(false);
  const place = table.restaurant!;
  const { diet, allergens, budget } = table.me;
  useEffect(() => {
    api<MenuDish[]>(`${path}/menu`).then(setDishes, () => setDishes(null));
  }, [path, place.restaurant_id, diet, allergens.join(), budget]); // eslint-disable-line react-hooks/exhaustive-deps
  const add = (dish: MenuDish, shared: boolean) => change(() => api(`${path}/items`, "POST", { dish_id: dish.dish_id, shared }));
  if (!dishes) return <p role="status" className="sub">Checking the menu against your limits</p>;
  const shown = all ? dishes : dishes.slice(0, 8); // the ones this person can have come first
  return (
    <>
    <ul className="menu">
      {shown.map((dish) => (
        <li key={dish.dish_id} className={dish.blocked ? "blocked" : ""}>
          <span className="thumb"><FoodImage name={dish.name} sizes="72px" /></span>
          <div>
            <h3>{dish.name}</h3>
            <p className="facts"><span><Star aria-hidden="true" />{dish.rating}</span><span>{dish.eta_min} min</span><DietMark dish={dish} /></p>
            {dish.blocked ? <p className="why-not"><Ban aria-hidden="true" />Not for you: {dish.blocked}</p> : <strong>{rupees(dish.price)}</strong>}
          </div>
          {!dish.blocked && (
            <span className="row">
              <button className="small" disabled={busy} onClick={() => add(dish, true)} aria-label={`Add ${dish.name} to share`}><Users aria-hidden="true" />Share</button>
              <button className="small primary" disabled={busy} onClick={() => add(dish, false)} aria-label={`Add ${dish.name} for me`}><Plus aria-hidden="true" />For me</button>
            </span>
          )}
        </li>
      ))}
    </ul>
    {!all && dishes.length > shown.length && <button className="wide" onClick={() => setAll(true)}>Show all {dishes.length} dishes</button>}
    </>
  );
}

function Dishes({ table, path, busy, change }: Props) {
  const names = Object.fromEntries(table.members.map((m) => [m.id, m.id === table.me.id ? "you" : m.name]));
  const set = (id: number, what: "eating" | "quantity", body: object) => change(() => api(`${path}/items/${id}/${what}`, "POST", body));
  if (!table.items.length) return <p className="sub">No dishes yet. Pick yours from the menu.</p>;
  return (
    <ul className="shared">
      {table.items.map((item) => {
        const eating = item.eaters.includes(table.me.id);
        const alone = eating && item.eaters.length === 1;
        return (
          <li key={item.id}>
            <span className="who"><b>{item.quantity} × {item.name}</b><small>{item.shared ? "Shared by" : "For"} {item.eaters.map((id) => names[id]).join(", ")} · {rupees(item.price * item.quantity)}</small></span>
            {!table.ordered && (
              <span className="row">
                {alone && item.quantity > 1 && <button className="icon" disabled={busy} aria-label={`One less ${item.name}`} onClick={() => set(item.id, "quantity", { quantity: item.quantity - 1 })}><Minus aria-hidden="true" /></button>}
                {alone && item.quantity < 10 && <button className="icon" disabled={busy} aria-label={`One more ${item.name}`} onClick={() => set(item.id, "quantity", { quantity: item.quantity + 1 })}><Plus aria-hidden="true" /></button>}
                {eating && <button className="small" disabled={busy} onClick={() => set(item.id, "eating", { eating: false })}>{alone ? "Remove" : "Leave it"}</button>}
                {!eating && item.shared && <button className="small" disabled={busy} onClick={() => set(item.id, "eating", { eating: true })}><Users aria-hidden="true" />Join in</button>}
              </span>
            )}
          </li>
        );
      })}
    </ul>
  );
}

function MyLimits({ table, path, busy, change }: Props) {
  const [open, setOpen] = useState(false);
  async function save(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const limits = readPerson(new FormData(e.currentTarget));
    if (await change(() => api(`${path}/me`, "PUT", limits))) setOpen(false);
  }
  if (!open) return <button className="link" onClick={() => setOpen(true)}>Change my limits for this table</button>;
  return (
    <form className="fields" onSubmit={save}>
      <PersonFields limits={table.me} />
      <div className="row"><button type="button" onClick={() => setOpen(false)}>Cancel</button><button className="primary" disabled={busy}>Save my limits</button></div>
    </form>
  );
}

export default function TableRoom(props: Props & { problem: string }) {
  const { table, problem } = props;
  const mine = table.members.find((m) => m.id === table.me.id)!;
  return (
    <main className="table">
      <header>
        <Link href={table.me.is_host ? "/" : "#"} aria-label="Twiggy Genie"><Mark size={40} /></Link>
        <div><h1>{table.name}</h1><p className="sub">{table.restaurant ? `${table.restaurant.name}, ` : ""}{table.city}{table.max_eta_min ? `, within ${table.max_eta_min} minutes` : ""}</p></div>
      </header>
      {table.order && (
        <section className="block placed" role="status">
          <h2>{statusName(table.order.status)}</h2>
          <p>Order {table.order.order_id} from {table.order.restaurant}, about {table.order.eta_min} minutes. Your share is <b>{rupees(mine.share)}</b>.</p>
          {table.me.is_host && <Link href={`/orders/${table.order.order_id}`}>Follow the order</Link>}
        </section>
      )}
      <div className="columns">
        <div>
          {table.me.is_host && !table.ordered && table.seats_left > 0 && <Invite table={table} />}
          {table.me.is_host && !table.ordered && <Restaurants {...props} />}
          {!table.me.is_host && !table.restaurant && <section className="block"><h2>You&apos;re in</h2><p className="sub">{table.host} is choosing a restaurant where everyone can eat. This page updates by itself.</p></section>}
          {table.restaurant && !table.ordered && <section><h2>{table.restaurant.name}</h2><p className="sub">Checked against your own limits.</p><Menu {...props} /></section>}
        </div>
        <aside>
          <section className="block"><h2>At the table</h2><People {...props} /></section>
          <section className="block" id="on-the-table">
            <h2>On the table</h2>
            <Dishes {...props} />
            {table.items.length > 0 && <p className="sum"><span>Total</span><b>{rupees(table.cart.total)}</b></p>}
          </section>
          {table.me.checks?.length ? <SafetyReceipt receipt={table.me} title="Your dishes, checked" /> : null}
          {!table.ordered && <MyLimits {...props} />}
          {table.me.is_host && !table.ordered && table.items.length > 0 && <TableCheckout {...props} />}
        </aside>
      </div>
      <div className="tableBar">
        {problem && <p className="problem" role="alert"><TriangleAlert aria-hidden="true" />{problem}</p>}
        {!table.ordered && table.items.length > 0 && <a className="button" href="#on-the-table"><span>Your share <b>{rupees(mine.share)}</b></span><span>See the table</span></a>}
      </div>
    </main>
  );
}
