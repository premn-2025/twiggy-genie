"use client";
// The main screen: chat on the left, live cart on the right.
import { useCallback, useEffect, useRef, useState } from "react";
import { useRouter } from "next/navigation";
import CartPanel from "@/components/CartPanel";
import MessageView from "@/components/MessageView";
import { api, ApiError, Cart, ChatEvent, Limits, Message, rupees, streamChat, Waiting } from "@/lib/api";

const STARTERS = ["Something spicy under ₹300, in 30 minutes", "Two masala dosas", "Kuch meetha mangao, 200 ke andar"];

/** Adds one event to the reply being written. */
function addEvent(reply: Message, event: ChatEvent): Message {
  if (event.type === "text") return { ...reply, text: reply.text + event.text };
  if (event.type === "card") return { ...reply, card: event.card };
  if (event.type === "order") return { ...reply, order: event.order };
  if (event.type === "tool") {
    const { number, name, args, ok, summary } = event;
    const tools = [...(reply.tools ?? [])];
    tools[number] = { name, args, ok, summary };
    return { ...reply, tools };
  }
  return reply;
}

export default function ChatPage() {
  const router = useRouter();
  const [ready, setReady] = useState(false);
  const [slow, setSlow] = useState(false);
  const [messages, setMessages] = useState<Message[]>([]);
  const [waiting, setWaiting] = useState<Waiting>(null);
  const [cart, setCart] = useState<Cart | null>(null);
  const [limits, setLimits] = useState<Limits | null>(null);
  const [draft, setDraft] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const end = useRef<HTMLDivElement>(null);
  const input = useRef<HTMLTextAreaElement>(null);

  const fail = useCallback(
    (problem: unknown) => {
      if (problem instanceof ApiError && problem.status === 401) router.replace("/login");
      else setError(problem instanceof Error ? problem.message : "Something went wrong. Please try again.");
    },
    [router],
  );

  useEffect(() => {
    const timer = setTimeout(() => setSlow(true), 4000);
    Promise.all([api<{ messages: Message[]; waiting: Waiting }>("/chat"), api<Cart>("/cart"), api<Limits>("/limits")])
      .then(([chat, savedCart, savedLimits]) => {
        setMessages(chat.messages);
        setWaiting(chat.waiting);
        setCart(savedCart);
        setLimits(savedLimits);
        setReady(true);
      })
      .catch(fail)
      .finally(() => clearTimeout(timer));
    return () => clearTimeout(timer);
  }, [fail]);

  useEffect(() => {
    end.current?.scrollIntoView({ block: "end" });
  }, [messages, ready, waiting, error, busy]);

  async function send(message: string, confirm?: string) {
    if (busy || (!message.trim() && !confirm)) return;
    setBusy(true);
    setError("");
    setDraft("");
    setWaiting(null);
    setMessages((old) => [...old, { role: "user", text: confirm ? "Yes, place it" : message.trim() }, { role: "assistant", text: "", tools: [] }]);
    try {
      await streamChat(confirm ? { confirm } : { message }, (event) => {
        if (event.type === "cart") setCart(event.cart);
        else if (event.type === "limits") setLimits(event.limits);
        else if (event.type === "waiting") setWaiting(event.waiting);
        else if (event.type === "error") setError(event.message);
        else setMessages((old) => [...old.slice(0, -1), addEvent(old[old.length - 1], event)]);
      });
      setLimits(await api<Limits>("/limits")); // placing an order clears them, and the model may have added some
    } catch (problem) {
      fail(problem);
    } finally {
      setBusy(false);
      input.current?.focus();
    }
  }

  async function newChat() {
    try {
      await api("/chat", "DELETE");
      setMessages([]);
      setWaiting(null);
      setError("");
    } catch (problem) {
      fail(problem);
    }
  }

  async function changeLimits(path: string, body?: unknown) {
    try {
      await api(path, "POST", body ?? {});
      setLimits(await api<Limits>("/limits"));
      setWaiting(null); // any open preview was made under the old limits
    } catch (problem) {
      fail(problem);
    }
  }

  async function logOut() {
    await api("/logout", "POST", {}).catch(() => {});
    router.replace("/login");
  }

  if (!ready)
    return (
      <main className="loading">
        <p>{error || (slow ? "Waking up the kitchen. The free server can take half a minute." : "Loading your table…")}</p>
        {error && <button onClick={() => window.location.reload()}>Try again</button>}
      </main>
    );

  const lastCard = messages.findLastIndex((m) => m.card);
  return (
    <div className="app">
      <header className="bar">
        <h1>Twiggy Genie</h1>
        <nav>
          <button onClick={newChat} disabled={busy}>New chat</button>
          <button onClick={logOut}>Log out</button>
        </nav>
      </header>

      <main className="chat">
        <div className="messages" aria-live="polite">
          {messages.length === 0 && (
            <section className="welcome">
              <h2>What do you feel like eating?</h2>
              <p>Tell me your budget, how fast you need it, and any allergies. I always show you the order before placing it.</p>
              <div className="starters">
                {STARTERS.map((text) => (
                  <button key={text} onClick={() => send(text)}>{text}</button>
                ))}
              </div>
            </section>
          )}
          {messages.map((message, i) => (
            <MessageView
              key={i}
              message={message}
              writing={busy && i === messages.length - 1}
              waiting={i === lastCard && !busy && !waiting?.second_yes ? waiting : null}
              onConfirm={(id) => send("", id)}
            />
          ))}
          {waiting?.second_yes && !busy && lastCard >= 0 && (
            <button className="confirm approve-now" onClick={() => send("", waiting.id)}>
              Yes, pay {rupees(messages[lastCard].card!.cart.total)}
            </button>
          )}
          {error && <p className="problem" role="alert">{error}</p>}
          <div ref={end} />
        </div>

        <form
          className="composer"
          onSubmit={(e) => {
            e.preventDefault();
            send(draft);
          }}
        >
          <label htmlFor="message" className="hidden">Message to Genie</label>
          <textarea
            id="message"
            ref={input}
            rows={1}
            maxLength={1000}
            value={draft}
            placeholder={waiting ? "Say yes, or tell me what to change" : "Ask for food, in English or Hinglish"}
            onChange={(e) => setDraft(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) {
                e.preventDefault();
                send(draft);
              }
            }}
          />
          <button type="submit" disabled={busy || !draft.trim()}>Send</button>
        </form>
      </main>

      <CartPanel cart={cart} limits={limits} busy={busy} onReset={() => changeLimits("/limits/reset")}
        onAccept={(allergens) => changeLimits("/profile/accept-untracked-allergens", { allergens, understood: true })} />
    </div>
  );
}
