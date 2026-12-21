"use client";
// Discover: ask Genie, pick a craving, or start from dishes that already fit the profile.
import { useEffect, useState } from "react";
import Image from "next/image";
import Link from "next/link";
import { ArrowRight, Plug, Users } from "lucide-react";
import Composer from "@/components/Composer";
import { differentDishes, DishRow, DishSkeletons, Pick, picks } from "@/components/DishCard";
import { statusName } from "@/components/OrderTracker";
import { api, Results, words } from "@/lib/api";
import { isActive, useApp } from "@/lib/store";

const CRAVINGS = [
  { name: "South Indian favourites", photo: "masala-dosa", ask: "Show me some South Indian dishes" },
  { name: "Spicy cravings", photo: "chilli-paneer", ask: "Show me something really spicy" },
  { name: "Comfort food", photo: "dal-makhani", ask: "Show me some North Indian comfort food" },
  { name: "Easy on the budget", photo: "vada-pav", ask: "Show me something good under ₹200" },
  { name: "Something sweet", photo: "gulab-jamun", ask: "Show me some desserts" },
  { name: "Quick bites", photo: "bhel-puri", ask: "Show me some street food that arrives in 30 minutes" },
];
const TRY = ["Something spicy under ₹300, no peanuts", "Two masala dosas", "Kuch teekha mangao, 300 ke andar"];

/** The hour in India, wherever the browser is. */
const hourInIndia = () => Number(new Date().toLocaleString("en-GB", { timeZone: "Asia/Kolkata", hour: "2-digit", hour12: false })) % 24;

function forNow(hour: number) {
  if (hour >= 5 && hour < 11) return { greeting: "Good morning", meal: "breakfast", cuisine: "South Indian" };
  if (hour >= 11 && hour < 16) return { greeting: hour < 12 ? "Good morning" : "Good afternoon", meal: "lunch", cuisine: "North Indian" };
  if (hour >= 16 && hour < 19) return { greeting: "Good evening", meal: "an evening snack", cuisine: "Street Food" };
  if (hour >= 19 && hour < 23) return { greeting: "Good evening", meal: "dinner", cuisine: "Biryani" };
  return { greeting: "Up late?", meal: "a late bite", cuisine: "Street Food" };
}

type Weather = { mood: string; title: string; searches: string[]; temperature: number };

export default function Discover() {
  const { send, busy, profile, orders, limits } = useApp();
  const now = forNow(hourInIndia());
  const [found, setFound] = useState<{ title: string; dishes: Pick[]; weather?: Weather } | null>(null);
  const [usual, setUsual] = useState<Pick[]>([]);
  const [failed, setFailed] = useState("");
  const [attempt, setAttempt] = useState(0);
  const active = orders.find(isActive);
  const blocked = Boolean(limits?.blocking.length);
  const key = JSON.stringify([profile, limits]);

  // Dishes from past orders. The server checks each one again against today's limits.
  useEffect(() => {
    let gone = false;
    api<Results>("/usual").then((results) => !gone && setUsual(picks(results)), () => {}); // only an extra
    return () => {
      gone = true;
    };
  }, [key, orders.length]);

  // Real dishes from this city that pass the same safety checks as a search in chat.
  useEffect(() => {
    let gone = false;
    setFailed("");
    setFound(null);
    const search = (filters: string) => api<Results>(`/restaurants?min_rating=4&max_price=${profile!.budget}${filters}`);
    (async () => {
      const weather = await api<Weather | null>("/weather").catch(() => null); // only an extra: without it, the time of day decides
      if (weather) {
        const results = await Promise.all(weather.searches.map((words) => api<Results>(`/restaurants?max_price=${profile!.budget}&query=${encodeURIComponent(words)}`)));
        const fitting = results.flatMap((r) => picks(r, 15).filter((d) => d.open).slice(0, 2)); // two of each kind, from different places
        if (fitting.length >= 3) {
          if (!gone) setFound({ title: weather.title, dishes: fitting, weather });
          return;
        }
      }
      const [forMeal, any] = await Promise.all([search(`&cuisine=${encodeURIComponent(now.cuisine)}`), search("")]);
      const first = picks(forMeal, 15); // may be empty: not every city has every cuisine
      const dishes = differentDishes([...first, ...picks(any, 15)].filter((d) => d.open)).slice(0, 8);
      if (!gone) setFound({ title: first.length >= 3 ? `Good for ${now.meal} in ${profile!.city}` : `Well rated in ${profile!.city}`, dishes });
    })().catch((problem: Error) => !gone && setFailed(navigator.onLine ? problem.message : "You are offline."));
    return () => {
      gone = true;
    };
  }, [key, now.cuisine, attempt]); // eslint-disable-line react-hooks/exhaustive-deps

  return (
    <div className="discover">
      {active && (
        <Link className="activeOrder" href={`/orders/${active.order_id}`}>
          <i aria-hidden="true" /><span><b>{statusName(active.status)}</b> Order {active.order_id} from {active.restaurant}</span><ArrowRight aria-hidden="true" />
        </Link>
      )}
      <section className="hero">
        <div className="words">
          <p>{now.greeting}</p>
          <h1>What are you craving today?</h1>
        </div>
        <div className="picture"><Image src="/food/hero.webp" alt="" fill priority sizes="(max-width: 760px) 100vw, 55vw" /></div>
        <Composer placeholder="Spicy, under ₹300" />
      </section>
      <div className="below">
        <div className="try">
          {TRY.map((text) => <button key={text} disabled={busy} onClick={() => send({ message: text }, text)}>{text}</button>)}
        </div>
        <Link className="connect" href="/table"><Users aria-hidden="true" />Order with friends</Link>
        <Link className="connect" href="/settings#connect"><Plug aria-hidden="true" />Connect your AI assistant</Link>
      </div>

      <section>
        <h2>Start with a craving</h2>
        <div className="cravings">
          {CRAVINGS.map(({ name, photo, ask }) => (
            <button key={name} disabled={busy} onClick={() => send({ message: ask }, ask)}>
              <Image src={`/food/${photo}.webp`} alt="" fill sizes="(max-width: 760px) 45vw, 260px" />
              <span>{name}</span>
            </button>
          ))}
        </div>
      </section>

      {usual.length > 0 && (
        <section>
          <h2>{usual[0].why[0] === "Ordered once before" ? "Order again" : "Your usual"}</h2>
          <p className="sub">From your past orders, checked again just now.</p>
          <DishRow dishes={usual} />
        </section>
      )}

      {blocked && (
        <section className="notice">
          <h2>Suggestions are paused</h2>
          <p>We can&apos;t check dishes for {words(limits!.blocking)}, because restaurants don&apos;t declare it. Your cart explains your choices.</p>
          <button onClick={() => window.dispatchEvent(new Event("open-cart"))}>Open cart</button>
        </section>
      )}
      {!blocked && failed && (
        <section className="notice" role="alert">
          <h2>We couldn&apos;t load suggestions</h2>
          <p>{failed} You can still ask Genie above.</p>
          <button onClick={() => setAttempt(attempt + 1)}>Try again</button>
        </section>
      )}
      {!blocked && found?.dishes.length === 0 && (
        <section>
          <h2>Nothing to suggest within ₹{profile!.budget}</h2>
          <p className="sub">No open, well-rated dish in {profile!.city} fits your saved diet, allergies and budget right now. Ask Genie for the closest match.</p>
        </section>
      )}
      {!blocked && !failed && (found === null || found.dishes.length > 0) && (
        <section>
          <h2>{found?.title ?? `Finding dishes in ${profile!.city}`}</h2>
          <p className="sub">
            {found?.weather && <>{found.weather.mood} in {profile!.city} now, {found.weather.temperature}°C (<a href="https://open-meteo.com/" target="_blank" rel="noreferrer">Open-Meteo</a>). </>}
            Each one fits your saved diet, allergies and budget.
          </p>
          {found ? <DishRow dishes={found.dishes} /> : <DishSkeletons />}
        </section>
      )}
    </div>
  );
}
