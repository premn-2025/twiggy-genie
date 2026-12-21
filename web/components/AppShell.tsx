"use client";
// The frame around every signed-in page: navigation, top bar, and the cart beside the page or in a sheet.
import { useEffect, useState } from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { Compass, LogOut, MapPin, MessageCircle, ReceiptText, Settings, ShoppingBag, SlidersHorizontal, SquarePen, Users, WifiOff } from "lucide-react";
import { placeName, rupees, words } from "@/lib/api";
import { cartCount, useApp } from "@/lib/store";
import { Logo, Mark } from "./Brand";
import ReplaceCart from "./ReplaceCart";
import CartPanel, { CartSheet } from "./CartPanel";

const PAGES = [
  { href: "/", name: "Discover", Icon: Compass },
  { href: "/chat", name: "Genie chat", Icon: MessageCircle },
  { href: "/table", name: "Safe Table", Icon: Users, desktopOnly: true }, // on a phone, Discover links to it
  { href: "/orders", name: "My orders", Icon: ReceiptText },
  { href: "/preferences", name: "Food preferences", short: "Preferences", Icon: SlidersHorizontal },
  { href: "/settings", name: "Settings", Icon: Settings, desktopOnly: true },
];
const WIDE = "(min-width: 1180px)"; // the cart fits beside the page. Keep in step with shell.css

export default function AppShell({ children }: { children: React.ReactNode }) {
  const { ready, error, load, cart, profile, limits, rules, busy, newChat, logOut, waiting } = useApp();
  const pathname = usePathname();
  const [sheet, setSheet] = useState(false);
  const [docked, setDocked] = useState(true);
  const [slow, setSlow] = useState(false);
  const [offline, setOffline] = useState(false);

  useEffect(() => {
    const timer = setTimeout(() => setSlow(true), 4000);
    const update = () => setOffline(!navigator.onLine);
    update();
    window.addEventListener("online", update);
    window.addEventListener("offline", update);
    return () => {
      clearTimeout(timer);
      window.removeEventListener("online", update);
      window.removeEventListener("offline", update);
    };
  }, []);

  // Other parts of the page, such as "Edit order", ask for the cart with this event.
  useEffect(() => {
    const open = () => (window.matchMedia(WIDE).matches && dockable ? setDocked(true) : setSheet(true));
    window.addEventListener("open-cart", open);
    return () => window.removeEventListener("open-cart", open);
  });

  if (!ready)
    return (
      <main className="splash">
        <Mark size={72} alive={!error} />
        <p role="status">{error || (slow ? "Waking up the kitchen. This can take half a minute." : "Setting your table")}</p>
        {error && <button className="primary" onClick={load}>Try again</button>}
      </main>
    );

  const count = cartCount(cart);
  const dockable = pathname === "/chat" || (pathname === "/" && (count > 0 || Boolean(limits?.blocking.length)));
  const showDock = dockable && docked;
  const isCurrent = (href: string) => (href === "/" ? pathname === "/" : pathname.startsWith(href));
  const links = (mobile: boolean) =>
    PAGES.filter((p) => !(mobile && p.desktopOnly)).map(({ href, name, short, Icon }) => (
      <Link key={href} href={href} aria-current={isCurrent(href) ? "page" : undefined} title={name}>
        <Icon aria-hidden="true" /><span>{mobile ? short ?? name : name}</span>
      </Link>
    ));

  return (
    <div className={`shell ${showDock ? "docked" : ""} ${pathname === "/chat" ? "chatting" : ""}`}>
      <a className="skip" href="#main">Skip to content</a>
      <aside className="sidebar">
        <Link href="/" className="home" aria-label="Twiggy Genie home"><Logo /></Link>
        <button className="new" onClick={newChat} disabled={busy} title="New conversation"><SquarePen aria-hidden="true" /><span>New conversation</span></button>
        <nav aria-label="Main">{links(false)}</nav>
        <button className="out" onClick={logOut} title="Log out"><LogOut aria-hidden="true" /><span>Log out</span></button>
      </aside>

      <header className="topbar">
        <Link href="/" className="home" aria-label="Twiggy Genie home"><Mark size={34} /></Link>
        <Link href="/preferences" className="place" aria-label={`Delivering to ${placeName(profile!)}, ${profile!.city}. Change`}>
          <MapPin aria-hidden="true" /><span><small>Delivering to</small><b>{placeName(profile!)}</b></span>
        </Link>
        <Link href="/preferences" className="chips" aria-label="Your food preferences. Change">
          <span>{rules.diet === "nonveg" ? "Eats everything" : rules.diet === "eggetarian" ? "Veg and egg" : rules.diet === "jain" ? "Jain" : "Vegetarian"}</span>
          {rules.allergens.length > 0 && <span>No {words(rules.allergens)}</span>}
          <span>Up to {rupees(rules.budget)}</span>
        </Link>
        <button className="icon newSmall" onClick={newChat} disabled={busy} aria-label="New conversation"><SquarePen aria-hidden="true" /></button>
        <button
          className="cartButton" aria-expanded={showDock || sheet} aria-label={`Cart, ${count} ${count === 1 ? "item" : "items"}`}
          onClick={() => (window.matchMedia(WIDE).matches && dockable ? setDocked(!docked) : setSheet(true))}
        >
          <ShoppingBag aria-hidden="true" />{count > 0 && <b key={count}>{count}</b>}
        </button>
      </header>

      <main id="main">
        {offline && <p className="offline" role="alert"><WifiOff aria-hidden="true" />You are offline. Genie will be back when your connection is.</p>}
        {children}
      </main>

      {showDock && <aside className="dock" aria-label="Cart"><CartPanel onClose={() => setDocked(false)} /></aside>}
      {count > 0 && !waiting && !busy && (
        <button className="cartBar" onClick={() => setSheet(true)}>
          <span><b>{count} {count === 1 ? "item" : "items"}</b> from {cart!.restaurant}</span><b>{rupees(cart!.total)}</b>
        </button>
      )}
      <nav className="bottom" aria-label="Main">{links(true)}</nav>
      <ReplaceCart />
      <CartSheet open={sheet} onClose={() => setSheet(false)} />
    </div>
  );
}
