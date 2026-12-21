"use client";
import { useState } from "react";
import { Check, Copy, KeyRound } from "lucide-react";
import { api } from "@/lib/api";

export default function ConnectAssistant({ url }: { url: string }) {
  const [config, setConfig] = useState("");
  const [copied, setCopied] = useState(false);
  const [error, setError] = useState("");

  async function create() {
    setError("");
    setCopied(false);
    try {
      const { token } = await api<{ token: string }>("/mcp-token", "POST", {});
      setConfig(JSON.stringify({ mcpServers: { twiggy: { url, headers: { Authorization: `Bearer ${token}` } } } }, null, 2));
    } catch (problem) {
      setError((problem as Error).message);
    }
  }

  return (
    <>
      <h2>Order from another assistant</h2>
      <p>Connect Cursor or any assistant that supports MCP. It gets the same safety checks, and it can&apos;t change your profile or approve an expensive order.</p>
      <button onClick={create}><KeyRound aria-hidden="true" />{config ? "Create another key" : "Create a key"}</button>
      {error && <p className="problem" role="alert">{error}</p>}
      {config && (
        <div className="config">
          <pre tabIndex={0}>{config}</pre>
          <button className="small" onClick={() => navigator.clipboard.writeText(config).then(() => setCopied(true), () => setError("Copying is blocked here. Select the text instead."))}>
            {copied ? <Check aria-hidden="true" /> : <Copy aria-hidden="true" />}{copied ? "Copied" : "Copy"}
          </button>
          <p className="fine">Paste this into .cursor/mcp.json. The key works for 30 days and lets the assistant order as you, so keep it private. We can&apos;t show it again.</p>
        </div>
      )}
    </>
  );
}
