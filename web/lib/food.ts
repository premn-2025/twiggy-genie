// Photos for the dishes. The official dataset has none, so this mapping lives only in the web app.
// All 3,000 names are 45 dishes with a size added, such as "Masala Dosa (Large)", so each dish has one photo.
import credits from "./photo-credits.json";

export type Credit = { slug: string; dish: string; title: string; author: string; license: string; licenseUrl: string; page: string };
export const photoCredits: Credit[] = credits;

const slugs = new Set(photoCredits.map((c) => c.slug));

export function photoFor(dishName: string): string | null {
  const slug = dishName.replace(/\s*\(.*\)$/, "").toLowerCase().replaceAll(" ", "-");
  return slugs.has(slug) ? `/food/${slug}.webp` : null;
}
