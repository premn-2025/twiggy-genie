// Types that match api/schemas.py, and small helpers for calling the API.

export type CartLine = { dish_id: string; name: string; price: number; quantity: number };
export type Cart = {
  restaurant: string | null;
  items: CartLine[];
  subtotal: number;
  delivery_fee: number;
  total: number;
  eta_min: number | null;
  budget: number;
  over_budget: boolean;
};
export type Card = {
  confirmation_id: string;
  expires_at: string;
  cart: Cart;
  receipt: { diet: string[]; allergen_note: string; eta_min: number; eta_limit_min: number | null; total: number; budget: number };
  approval_reasons: string[];
};
export type Order = { order_id: number; status: string; restaurant: string; items: CartLine[]; total: number; eta_min: number; placed_at: string };
export type Limits = { diet: string | null; allergens: string[]; max_total: number | null; max_eta_min: number | null; blocking: string[] };
export type Step = { name: string; args: Record<string, unknown>; ok: boolean | null; summary: string };
export type Message = { role: "user" | "assistant"; text: string; tools?: Step[]; card?: Card; order?: Order };
export type Waiting = { id: string; second_yes: boolean } | null;

export type ChatEvent =
  | { type: "text"; text: string }
  | ({ type: "tool"; number: number } & Step)
  | { type: "cart"; cart: Cart }
  | { type: "card"; card: Card }
  | { type: "order"; order: Order }
  | { type: "limits"; limits: Limits }
  | { type: "waiting"; waiting: Waiting }
  | { type: "error"; message: string }
  | { type: "done" };

export class ApiError extends Error {
  constructor(public status: number, public code: string, message: string) {
    super(message);
  }
}

async function check(response: Response) {
  if (response.ok) return response;
  const body = await response.json().catch(() => ({}));
  const invalid = Array.isArray(body.detail) ? body.detail.map((d: { loc: string[]; msg: string }) => `${d.loc.at(-1)}: ${d.msg}`).join(". ") : "";
  throw new ApiError(response.status, body.code ?? "", body.message ?? (invalid || "Something went wrong. Please try again."));
}

export async function api<T>(path: string, method = "GET", body?: unknown): Promise<T> {
  const response = await check(await fetch("/api" + path, { method, body: body === undefined ? undefined : JSON.stringify(body) }));
  return response.status === 204 ? (undefined as T) : response.json();
}

/** Sends a chat message and calls onEvent for each event as it arrives. */
export async function streamChat(body: { message?: string; confirm?: string }, onEvent: (event: ChatEvent) => void) {
  const response = await check(await fetch("/api/chat", { method: "POST", body: JSON.stringify(body) }));
  const reader = response.body!.pipeThrough(new TextDecoderStream()).getReader();
  let waiting = "";
  let finished = false;
  while (true) {
    const { done, value } = await reader.read();
    if (done) break;
    waiting += value;
    const parts = waiting.split("\n\n");
    waiting = parts.pop()!; // the last part may still be incomplete
    for (const part of parts) {
      const event = JSON.parse(part.slice("data: ".length)) as ChatEvent;
      finished ||= event.type === "done" || event.type === "error";
      onEvent(event);
    }
  }
  if (!finished) throw new Error("The connection dropped before Genie finished. Reload to see the reply.");
}

export const rupees = (amount: number) => "₹" + amount.toLocaleString("en-IN");

/** Always Indian time, wherever the browser is. */
export const istTime = (iso: string) =>
  new Date(iso).toLocaleTimeString("en-IN", { timeZone: "Asia/Kolkata", hour: "numeric", minute: "2-digit" }) + " IST";

/** Only paths on this site, so a link cannot send someone elsewhere after login. */
export function nextPage() {
  const next = new URLSearchParams(window.location.search).get("next") ?? "/";
  return /^\/(?![/\\])/.test(next) ? next : "/";
}
