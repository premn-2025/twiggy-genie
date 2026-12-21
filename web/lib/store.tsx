"use client";
// Everything the signed-in pages share: the chat, the cart, the profile and the limits.
// The server is always the source of truth. This only holds its last answer.
import { createContext, useCallback, useContext, useEffect, useRef, useState } from "react";
import { usePathname, useRouter } from "next/navigation";
import { api, ApiError, Cart, ChatEvent, ChatRequest, DishButton, Limits, Message, Order, Profile, streamChat, Waiting } from "./api";

/** Adds one event to the reply being written. */
function addEvent(reply: Message, event: ChatEvent): Message {
  if (event.type === "text") return { ...reply, text: event.replace ? event.text : reply.text + event.text };
  if (event.type === "results") return { ...reply, results: event.results };
  if (event.type === "applied") return { ...reply, applied: event.applied };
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

type Replacing = { request: ChatRequest; shown: string; name: string; restaurant: string };

function useAppState() {
  const router = useRouter();
  const pathname = usePathname();
  const [ready, setReady] = useState(false);
  const [messages, setMessages] = useState<Message[]>([]);
  const [waiting, setWaiting] = useState<Waiting>(null);
  const [cart, setCart] = useState<Cart | null>(null);
  const [limits, setLimits] = useState<Limits | null>(null);
  const [profile, setProfile] = useState<Profile | null>(null);
  const [orders, setOrders] = useState<Order[]>([]);
  const [busy, setBusy] = useState(false); // Genie is answering
  const [cartBusy, setCartBusy] = useState(false);
  const [error, setError] = useState("");
  const [replacing, setReplacing] = useState<Replacing | null>(null); // waiting for the user's answer in ReplaceCart
  const path = useRef(pathname);
  path.current = pathname;

  const fail = useCallback(
    (problem: unknown) => {
      if (problem instanceof ApiError && problem.status === 401) router.replace("/login?next=" + encodeURIComponent(path.current));
      else if (!navigator.onLine) setError("You are offline. Check your connection and try again.");
      else setError(problem instanceof Error ? problem.message : "Something went wrong. Please try again.");
    },
    [router],
  );

  const load = useCallback(async () => {
    setError("");
    try {
      const [chat, savedCart, savedLimits, savedProfile, savedOrders] = await Promise.all([
        api<{ messages: Message[]; waiting: Waiting }>("/chat"),
        api<Cart>("/cart"),
        api<Limits>("/limits"),
        api<Profile>("/profile"),
        api<Order[]>("/orders"),
      ]);
      setMessages(chat.messages);
      setWaiting(chat.waiting);
      setCart(savedCart);
      setLimits(savedLimits);
      setProfile(savedProfile);
      setOrders(savedOrders);
      setReady(true);
    } catch (problem) {
      fail(problem);
    }
  }, [fail]);

  useEffect(() => {
    load();
  }, [load]);

  const refresh = async () => {
    const [newCart, newLimits] = await Promise.all([api<Cart>("/cart"), api<Limits>("/limits")]);
    setCart(newCart);
    setLimits(newLimits);
  };

  // Follow orders on their way. The server pushes every new status over one connection, and the browser reconnects by itself.
  const updateOrder = useCallback((order: Order) => setOrders((old) => old.map((o) => (o.order_id === order.order_id ? order : o))), []);
  const following = orders.some(isActive);
  useEffect(() => {
    if (!following) return;
    let timer: ReturnType<typeof setInterval> | undefined;
    const source = new EventSource("/api/orders/events");
    source.onmessage = (event) => updateOrder(JSON.parse(event.data));
    source.onerror = () => {
      // "Closed" means the server refused and the browser gave up. Ask the ordinary way instead.
      if (source.readyState === EventSource.CLOSED) timer ??= setInterval(() => api<Order[]>("/orders").then((all) => all.forEach(updateOrder), () => {}), 5000);
    };
    return () => {
      source.close();
      clearInterval(timer);
    };
  }, [following, updateOrder]);

  /** Sends a message or a button press to Genie. shown is what the user's bubble says. */
  async function send(request: ChatRequest, shown: string) {
    if (busy) return;
    if (path.current !== "/chat") router.push("/chat");
    setBusy(true);
    setError("");
    setWaiting(null);
    setMessages((old) => [...old, { role: "user", text: shown }, { role: "assistant", text: "", tools: [] }]);
    try {
      await streamChat(request, (event) => {
        if (event.type === "cart") setCart(event.cart);
        else if (event.type === "limits") setLimits(event.limits);
        else if (event.type === "waiting") setWaiting(event.waiting);
        else if (event.type === "error") setError(event.message);
        else {
          if (event.type === "order") setOrders((old) => [event.order, ...old]);
          setMessages((old) => [...old.slice(0, -1), addEvent(old[old.length - 1], event)]);
        }
      });
      await refresh(); // placing an order clears the chat's limits, and a search may have added some
    } catch (problem) {
      fail(problem);
    } finally {
      setBusy(false);
    }
  }

  /** An Add button. If the cart is from another restaurant, the user is asked first. */
  function addDish(dish: { dish_id: string; name: string }, from: { restaurant_id: string; restaurant: string }, raise: Omit<DishButton, "dish_id"> = {}, note = "") {
    const other = Boolean(cart?.restaurant_id && cart.restaurant_id !== from.restaurant_id);
    const request = { dish: { dish_id: dish.dish_id, replace_cart: other, ...raise } };
    const shown = `Add ${dish.name}${note}`;
    if (other) setReplacing({ request, shown, name: dish.name, restaurant: from.restaurant });
    else send(request, shown);
  }

  function answerReplace(yes: boolean) {
    if (yes && replacing) send(replacing.request, replacing.shown);
    setReplacing(null);
  }

  /** Runs one change outside the chat. The server makes any open preview invalid, so its button goes away here too. */
  async function change(work: () => Promise<unknown>) {
    if (busy || cartBusy) return false;
    setCartBusy(true);
    setError("");
    try {
      await work();
      setWaiting(null);
      await refresh();
      return true;
    } catch (problem) {
      fail(problem);
      return false;
    } finally {
      setCartBusy(false);
    }
  }

  // What applies right now: the saved profile, plus anything stricter said in this chat. The server applies the same rule.
  const rules = {
    diet: limits?.diet ?? profile?.diet ?? "nonveg",
    allergens: [...new Set([...(profile?.allergens ?? []), ...(limits?.allergens ?? [])])],
    budget: Math.min(profile?.budget ?? Infinity, limits?.max_total ?? Infinity),
    max_eta_min: limits?.max_eta_min ?? null,
  };

  return {
    rules, ready, messages, waiting, cart, limits, profile, orders, busy, cartBusy, error, load, send, addDish, replacing, answerReplace, setError,
    setQuantity: (dish_id: string, quantity: number) => change(() => api("/cart", "POST", { dish_id, quantity })),
    clearLimits: () => change(() => api("/limits/reset", "POST", {})),
    acceptRisk: (allergens: string[]) => change(() => api("/profile/accept-untracked-allergens", "POST", { allergens, understood: true })),
    saveProfile: (data: Profile) => change(async () => setProfile(await api<Profile>("/profile", "PUT", data))),
    updateOrder,
    async newChat() {
      if (busy) return;
      try {
        await api("/chat", "DELETE");
        setMessages([]);
        setWaiting(null);
        setError("");
        router.push("/");
      } catch (problem) {
        fail(problem);
      }
    },
    async logOut() {
      await api("/logout", "POST", {}).catch(() => {});
      window.location.assign("/login");
    },
  };
}

const Context = createContext<ReturnType<typeof useAppState> | null>(null);

export function AppProvider({ children }: { children: React.ReactNode }) {
  return <Context.Provider value={useAppState()}>{children}</Context.Provider>;
}

export function useApp() {
  const state = useContext(Context);
  if (!state) throw new Error("useApp needs AppProvider");
  return state;
}

export const cartCount = (cart: Cart | null) => cart?.items.reduce((sum, i) => sum + i.quantity, 0) ?? 0;
export const isActive = (order: Order) => !["DELIVERED", "CANCELLED"].includes(order.status);
