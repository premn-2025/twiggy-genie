"use client";
/** Moves between login and sign-up, and keeps ?next= so the user still lands on the page they wanted. */
export default function SwitchLink({ to, children }: { to: string; children: React.ReactNode }) {
  return <a href={to} onClick={(e) => { e.preventDefault(); window.location.assign(to + window.location.search); }}>{children}</a>;
}
