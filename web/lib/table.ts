// Types for Safe Table. They match the answers of api/table.py.
import { Card, Dish, Order, Receipt } from "./api";

/** What anyone with the link sees before joining. */
export type Door = { id: string; name: string; host: string; city: string; seats_left: number; ordered: boolean; joined: boolean };
export type Person = { id: number; name: string; is_host: boolean; share: number; has_dish: boolean; ok: boolean; can_eat_here: boolean };
export type TableItem = { id: number; dish_id: string; name: string; price: number; quantity: number; shared: boolean; eaters: number[] };
/** What a member sees. Only `me` has personal limits: other people's are never sent. */
export type Table = Door & {
  version: number;
  expires_at: string;
  max_eta_min: number | null;
  restaurant: { restaurant_id: string; name: string } | null;
  members: Person[];
  items: TableItem[];
  cart: Card["cart"];
  me: { id: number; is_host: boolean; diet: string; allergens: string[]; budget: number; checks: Receipt["checks"] };
  order: Order | null;
};
export type MenuDish = Dish & { blocked: string };
export type Choice = { restaurant_id: string; name: string; cuisines: string[]; rating: number; fewest_options: number };
export type TablePreview = {
  confirmation_id: string;
  version: number;
  expires_at: string;
  approval_reasons: string[];
  cart: Card["cart"];
  people: { name: string; share: number; dishes: string[] }[];
  without: string[];
};
