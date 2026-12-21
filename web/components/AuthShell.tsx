import Image from "next/image";
import { ShieldCheck, ThumbsUp, Wallet } from "lucide-react";
import { Logo } from "./Brand";

/** The frame around login and sign-up: food on one side, the form on the other. */
export default function AuthShell({ title, note, children }: { title: string; note: string; children: React.ReactNode }) {
  return (
    <main className="auth">
      <aside>
        <Image src="/food/auth.webp" alt="" fill priority sizes="(max-width: 900px) 100vw, 50vw" />
        <div>
          <Logo />
          <p className="tagline">Your cravings.<br />Your rules.</p>
          <ul>
            <li><ShieldCheck aria-hidden="true" />Every dish is checked against your diet and allergies</li>
            <li><Wallet aria-hidden="true" />Going over your budget always takes a second yes</li>
            <li><ThumbsUp aria-hidden="true" />Nothing is ordered until you say yes</li>
          </ul>
        </div>
      </aside>
      <section>
        <div className="form">
          <h1>{title}</h1>
          <p className="note">{note}</p>
          {children}
        </div>
      </section>
    </main>
  );
}
