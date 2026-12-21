// Small functions that turn values into words. They import nothing, so words.test.mjs can run them on their own.

export const rupees = (amount: number) => "₹" + amount.toLocaleString("en-IN");

/** The line on the top dish card. Every part is a real value of the dish, compared with a limit that applies now. */
export function whyThis(dish: { price: number; rating: number; eta_min: number }, limits: { budget: number; max_eta_min: number | null }) {
  const spare = limits.budget - dish.price;
  const inTime = limits.max_eta_min !== null && dish.eta_min <= limits.max_eta_min;
  const time = `about ${dish.eta_min} min` + (inTime ? ` (your limit is ${limits.max_eta_min})` : "");
  const price = spare > 0 ? `${rupees(spare)} under your ${rupees(limits.budget)} limit` : rupees(dish.price);
  return `rated ${dish.rating}, ${time}, ${price} before delivery`;
}

const HINDI_SCRIPT = /[\u0900-\u097f]/;
const HINGLISH = /\b(hai|hain|kya|nahi|nahin|liye|doon|gaya|diya|dijiye|lijiye|boliye|dabaiye|karein|chahiye|aap|aapki|aapke)\b/i;

export type Voice = { lang: string; localService: boolean };

/** The best voice on this device for a reply, or null. Online voices are skipped, because they send the text to another company. */
export function pickVoice<V extends Voice>(text: string, voices: V[]): V | null {
  const find = (lang: string) => voices.find((v) => v.localService && v.lang.replace("_", "-").toLowerCase().startsWith(lang)) ?? null; // Android writes en_IN
  const hindi = find("hi");
  if (HINDI_SCRIPT.test(text)) return hindi; // an English voice cannot read it
  const english = find("en-in") ?? find("en");
  return HINGLISH.test(text) ? hindi ?? english : english;
}

/** "₹1,200" is said as "1200 rupees". */
export const sayable = (text: string) =>
  text.replace(/₹\s?(\d+(?:,\d+)*(?:\.\d+)?)/g, (_, amount: string) => `${amount.replaceAll(",", "")} ${HINDI_SCRIPT.test(text) ? "रुपये" : "rupees"}`);
