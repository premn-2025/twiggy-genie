import ChangePassword from "@/components/ChangePassword";
import ConnectAssistant from "@/components/ConnectAssistant";
import LogOutButton from "@/components/LogOutButton";
import { photoCredits } from "@/lib/food";

export const dynamic = "force-dynamic"; // reads API_URL when the page is opened, not when it is built

export default function Settings() {
  const mcpUrl = (process.env.API_URL ?? "http://127.0.0.1:8000") + "/mcp";
  return (
    <div className="page narrow">
      <h1>Settings</h1>
      <section className="block" id="connect"><ConnectAssistant url={mcpUrl} /></section>
      <section className="block">
        <h2>Account</h2>
        <ChangePassword />
        <LogOutButton />
      </section>
      <section className="block" id="privacy">
        <h2>Privacy</h2>
        <p><b>Voice.</b> The microphone is on only while you record. The recording goes to our server and on to Groq, a company in the United States, which turns it into text. We don&apos;t store it. Groq says it doesn&apos;t either, except for up to 30 days when it looks into errors or misuse. Replies are read aloud only by a voice stored on your device, so that text goes nowhere.</p>
        <p><b>Chat.</b> Your messages, city, limits and cart go to the AI models that answer you, run by Groq and Google. Your email and password never do.</p>
      </section>
      <section className="block">
        <details>
          <summary>Photo credits</summary>
          <p className="fine">Photos show the kind of dish, not a restaurant&apos;s own plate. They were cropped and resized.</p>
          <ul className="credits">
            {photoCredits.map((c) => (
              <li key={c.slug}><a href={c.page} target="_blank" rel="noreferrer">{c.dish}</a> by {c.author}, {c.licenseUrl ? <a href={c.licenseUrl} target="_blank" rel="noreferrer">{c.license}</a> : c.license}</li>
            ))}
          </ul>
        </details>
      </section>
    </div>
  );
}
