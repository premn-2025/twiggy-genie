"use client";
// What a search returned: dish cards, or the smallest change that would find something.
import { Check, Clock, ShieldCheck, Wallet } from "lucide-react";
import { Alternative, Results, rupees } from "@/lib/api";
import { useApp } from "@/lib/store";
import FoodImage from "./FoodImage";
import { DishRow, picks } from "./DishCard";

/** One limit changed, and what that gets. The server works out every number and check here. */
function Option({ option }: { option: Alternative }) {
  const { addDish, busy } = useApp();
  const { dish, needed, extra } = option;
  const budget = option.kind === "budget";
  const text = budget ? `up to ${rupees(needed)}` : `within ${needed} minutes`;
  return (
    <article className="option">
      <span className="thumb"><FoodImage name={dish.name} sizes="76px" /></span>
      <div>
        <h5>{dish.name}</h5>
        <p className="fine">{option.restaurant}</p>
        <p className="facts"><span><Wallet aria-hidden="true" />{rupees(dish.price)}</span><span><Clock aria-hidden="true" />{dish.eta_min} min</span></p>
        <ul className="why">{dish.why.map((reason) => <li key={reason}><Check aria-hidden="true" />{reason}</li>)}</ul>
      </div>
      <button disabled={busy} onClick={() => addDish(dish, option, budget ? { max_total: needed } : { max_eta_min: needed }, `, ${text}`)}>
        {budget ? `Raise my limit by ${rupees(extra)} and add` : `Wait ${extra} more minutes and add`}
      </button>
    </article>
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
