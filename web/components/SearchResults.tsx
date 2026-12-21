"use client";
// What a search returned: dish cards, or the smallest change that would find something.
import { ArrowRight, Clock, ShieldCheck, Wallet } from "lucide-react";
import { Alternative, Results, rupees } from "@/lib/api";
import { useApp } from "@/lib/store";
import { DishRow, picks } from "./DishCard";

function Option({ option }: { option: Alternative }) {
  const { send, busy, cart } = useApp();
  const budget = option.kind === "budget";
  const text = budget ? `up to ${rupees(option.needed)}` : `within ${option.needed} minutes`;
  const otherPlace = Boolean(cart?.restaurant_id && cart.restaurant_id !== option.restaurant_id);
  return (
    <button
      className="option" disabled={busy}
      onClick={() => send({ dish: { dish_id: option.dish.dish_id, replace_cart: otherPlace, ...(budget ? { max_total: option.needed } : { max_eta_min: option.needed }) } },
        `Add ${option.dish.name}, ${text}`)}
    >
      {budget ? <Wallet aria-hidden="true" /> : <Clock aria-hidden="true" />}
      <span>
        <b>{budget ? `Raise the budget from ${rupees(option.current)} to ${rupees(option.needed)}` : `Wait ${option.needed} minutes instead of ${option.current}`}</b>
        {" "}and get {option.dish.name} from {option.restaurant}{otherPlace && ". This replaces your cart"}
      </span>
      <ArrowRight aria-hidden="true" />
    </button>
  );
}

export default function SearchResults({ results, folded }: { results: Results; folded: boolean }) {
  const dishes = picks(results);
  const hidden = results.hidden_count > 0 && (
    <p className="hiddenNote">
      <ShieldCheck aria-hidden="true" />
      <span>{results.hidden_count} matching {results.hidden_count === 1 ? "dish was" : "dishes were"} left out for your diet or allergies. {results.hidden_example}.</span>
    </p>
  );
  if (!dishes.length)
    return (
      <section className="conflict">
        <h4>{results.alternatives.length ? "Nothing fits every limit" : "Nothing here fits your limits"}</h4>
        {results.alternatives.length > 0 && <p>These are the smallest changes that would work. You decide.</p>}
        {results.alternatives.map((option) => <Option key={option.kind} option={option} />)}
        {hidden}
        <p className="fine">Your diet and allergy limits are never relaxed.</p>
      </section>
    );
  if (folded)
    return (
      <details className="more">
        <summary>See the {dishes.length} dishes Genie compared</summary>
        <DishRow dishes={dishes} />{hidden}
      </details>
    );
  return <section aria-label="Dishes found"><DishRow dishes={dishes} />{hidden}</section>;
}
