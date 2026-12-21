"use client";
import { useEffect, useRef } from "react";
import { Check } from "lucide-react";
import ActivityTimeline from "@/components/ActivityTimeline";
import { Mark } from "@/components/Brand";
import Composer from "@/components/Composer";
import OrderReview, { SecondYes } from "@/components/OrderReview";
import OrderTracker from "@/components/OrderTracker";
import ReadAloud from "@/components/ReadAloud";
import SearchResults from "@/components/SearchResults";
import { Message } from "@/lib/api";
import { useApp } from "@/lib/store";

const openCart = () => window.dispatchEvent(new Event("open-cart"));

function Reply({ message, writing, last }: { message: Message; writing: boolean; last: boolean }) {
  const { waiting } = useApp();
  const { text, tools, results, applied, card, order } = message;
  return (
    <article className="reply">
      <Mark size={34} alive={writing} />
      <div>
        <ActivityTimeline steps={tools ?? []} writing={writing} />
        {applied && !order && (
          <ul className="applied" aria-label="Limits Genie applied">
            {applied.map(({ label, from_chat }) => <li key={label}><Check aria-hidden="true" />{label}{from_chat && <small>from this chat</small>}</li>)}
          </ul>
        )}
        {text && <p className="said">{text}</p>}
        {results && !writing && <SearchResults results={results} folded={Boolean(card) || !last} />}
        {card && <OrderReview card={card} waiting={waiting} done={!last} onEdit={openCart} />}
        {order && <OrderTracker order={order} />}
      </div>
    </article>
  );
}

const STARTERS = ["Show me some biryani", "Something spicy under ₹300", "A light meal in 40 minutes", "Kuch meetha dikhao"];

/** Things to say next. Each one is sent as a normal message. */
function nextWords(message: Message | undefined, secondYes: boolean): [string, string][] {
  if (!message || message.role === "user" || message.order || secondYes) return [];
  const lines = message.card?.cart.items ?? [];
  if (message.card)
    return [
      ...(lines.length === 1 ? [["Add another", `Make it ${lines[0].quantity + 1}`] as [string, string]] : []),
      ["Make it cheaper", "Swap it for something cheaper"],
      ["Make it spicier", "Swap it for something spicier"],
      ["Find something faster", "Swap it for something that arrives sooner"],
      ["Change restaurant", "Show me the same kind of dish from other restaurants"],
    ];
  if (message.results?.restaurants.length)
    return [["Something cheaper", "Show me cheaper options"], ["Something spicier", "Show me spicier options"], ["Something faster", "Show me options that arrive sooner"]];
  return [];
}

/** Keeps the message box in focus when a button near it is tapped. On a phone, losing focus brings the bottom bars back, and the button would move away during the tap. */
const keepFocus = (e: React.MouseEvent) => !(e.target instanceof HTMLTextAreaElement) && e.preventDefault();

export default function ChatPage() {
  const { messages, waiting, busy, error, send, profile, orders } = useApp();
  const end = useRef<HTMLDivElement>(null);
  const loaded = useRef(false);

  useEffect(() => {
    const calm = !loaded.current || window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    end.current?.scrollIntoView({ block: "end", behavior: calm || busy ? "auto" : "smooth" });
    loaded.current = true;
  }, [messages, waiting, busy, error]);

  const last = messages[messages.length - 1];
  const lastCard = messages.findLast((m) => m.card)?.card;
  const chips = busy ? [] : nextWords(last, Boolean(waiting?.second_yes));
  return (
    <div className="talk">
      <div className="messages">
        {messages.length === 0 && (
          <section className="hello">
            <Mark size={64} />
            <h1>What shall we find?</h1>
            <p>Say it any way you like, in English or Hinglish. I&apos;ll keep to your {profile!.diet === "nonveg" ? "budget and allergies" : "diet, budget and allergies"}, and show you the order before anything is placed.</p>
          </section>
        )}
        {messages.map((message, i) =>
          message.role === "user" ? <p key={i} className="mine">{message.text}</p>
            : <Reply key={i} message={message} last={i === messages.length - 1} writing={busy && i === messages.length - 1} />)}
        {waiting?.second_yes && !busy && lastCard && <SecondYes card={lastCard} />}
        {error && <p className="problem" role="alert">{error}</p>}
        <div ref={end} className="end" />
      </div>
      <div className="say" onMouseDown={keepFocus}>
        {messages.length > 0 && <ReadAloud reply={last.role === "assistant" && !error ? last.text : ""} busy={busy} />}
        {messages.length === 0 && !busy && <div className="next starters">{[...(orders.length ? ["My usual"] : []), ...STARTERS].map((text) => <button key={text} onClick={() => send({ message: text }, text)}>{text}</button>)}</div>}
        {chips.length > 0 && <div className="next">{chips.map(([label, text]) => <button key={label} onClick={() => send({ message: text }, text)}>{label}</button>)}</div>}
        <Composer focusOnLoad={messages.length === 0} placeholder={waiting ? "Say yes, or tell me what to change" : "What do you feel like eating?"} />
      </div>
    </div>
  );
}
