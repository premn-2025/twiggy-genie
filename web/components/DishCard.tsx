"use client";
import { Check, Clock, Flame, Plus, RefreshCw, Star, TriangleAlert } from "lucide-react";
import { Dish, Results, rupees, words } from "@/lib/api";
import { useApp } from "@/lib/store";
import { whyThis } from "@/lib/words";
import FoodImage from "./FoodImage";

export type Pick = Dish & { restaurant_id: string; restaurant: string; open: boolean };

/** One dish from each restaurant first, then their second dishes, so the row is not all from one place. */
export function picks(results: Results, limit = 6): Pick[] {
  const all = results.restaurants.map((r) => r.dishes.map((d) => ({ ...d, restaurant_id: r.restaurant_id, restaurant: r.name, open: r.open_now })));
  return [0, 1, 2].flatMap((i) => all.flatMap((dishes) => dishes[i] ?? [])).slice(0, limit);
}

/** Keeps the first of each kind of dish: "Pani Puri (Large)" and "Pani Puri (Special)" are one kind. */
export function differentDishes(dishes: Pick[]) {
  const kind = (d: Pick) => d.name.replace(/\s*\(.*\)$/, "");
  return dishes.filter((d, i) => dishes.findIndex((other) => kind(other) === kind(d)) === i);
}

const TYPES: Record<string, string> = { veg: "Veg", egg: "Contains egg", nonveg: "Non-veg" };

export function DietMark({ dish }: { dish: Dish }) {
  return <span className={`diet ${dish.food_type}`}><i aria-hidden="true" />{TYPES[dish.food_type]}{dish.jain_ok && ", Jain"}</span>;
}

export default function DishCard({ dish, top }: { dish: Pick; top: boolean }) {
  const { addDish, busy, cart, rules } = useApp();
  const over = dish.price - rules.budget;
  const inCart = cart?.items.some((i) => i.dish_id === dish.dish_id);
  const otherPlace = Boolean(cart?.restaurant_id && cart.restaurant_id !== dish.restaurant_id);
  return (
    <article className="dish">
      <div className="photo"><FoodImage name={dish.name} sizes="260px" /><DietMark dish={dish} /></div>
      <div className="about">
        <h4>{dish.name}</h4>
        <p className="place">{dish.restaurant}</p>
        <p className="facts">
          <span><Star aria-hidden="true" /><span className="hidden">Rated </span>{dish.rating}</span>
          <span><Clock aria-hidden="true" />{dish.eta_min} min</span>
          <span><Flame aria-hidden="true" /><span className="hidden">Spice level </span>{dish.spice}/5</span>
        </p>
        {top && <p className="whyThis"><b>Why this:</b> {whyThis(dish, rules)}.</p>}
        {dish.why.length > 0 && <ul className="why">{dish.why.map((reason) => <li key={reason}><Check aria-hidden="true" />{reason}</li>)}</ul>}
        {over > 0 && <p className="over"><TriangleAlert aria-hidden="true" />{rupees(over)} over your {rupees(rules.budget)} limit</p>}
        <p className="declared">{dish.allergens.length ? `Declares ${words(dish.allergens)}` : dish.allergens_known ? "No allergens declared" : "Allergens unknown"}</p>
        <div className="buy">
          <strong>{rupees(dish.price)}</strong>
          {inCart ? (
            <span className="added"><Check aria-hidden="true" />In cart</span>
          ) : dish.open ? (
            <button
              className={otherPlace ? "small" : "small primary"} disabled={busy} aria-label={`${otherPlace ? "Start a new cart with" : "Add"} ${dish.name}`}
              title={otherPlace ? `This replaces your ${cart!.restaurant} cart` : undefined}
              onClick={() => addDish(dish, dish)}
            >
              {otherPlace ? <><RefreshCw aria-hidden="true" />New cart</> : <><Plus aria-hidden="true" />Add</>}
            </button>
          ) : <span className="added">Closed</span>}
        </div>
      </div>
    </article>
  );
}

export function DishSkeletons() {
  return (
    <div className="dishes" role="status" aria-label="Loading dishes">
      {[0, 1, 2, 3, 4].map((n) => (
        <div key={n} className="dish skeleton" aria-hidden="true">
          <div className="photo" />
          <div className="about"><i /><i /><i /><i /><div className="buy"><i /><i /></div></div>
        </div>
      ))}
    </div>
  );
}

export function DishRow({ dishes }: { dishes: Pick[] }) {
  return (
    <>
      <div className="dishes" tabIndex={0} role="group" aria-label="Dishes">
        {dishes.map((dish, i) => <DishCard key={dish.dish_id} dish={dish} top={i === 0} />)}
      </div>
      <p className="fine">Photos show the kind of dish, not the restaurant&apos;s own plate.</p>
    </>
  );
}
