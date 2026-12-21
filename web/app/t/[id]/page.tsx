"use client";
// A Safe Table's own page, for the host and for guests, who have no account. It asks the server for news every few seconds.
import { FormEvent, use, useCallback, useEffect, useRef, useState } from "react";
import Link from "next/link";
import { Mark } from "@/components/Brand";
import PersonFields, { readPerson } from "@/components/PersonFields";
import TableRoom from "@/components/TableRoom";
import { api, ApiError } from "@/lib/api";
import { Door, Table } from "@/lib/table";

const EVERY = 4000; // ms
const isMember = (table: Door | Table): table is Table => table.joined;

export default function TablePage({ params }: { params: Promise<{ id: string }> }) {
  const path = `/tables/${encodeURIComponent(use(params).id)}`;
  const [table, setTable] = useState<Door | Table | null>(null);
  const [gone, setGone] = useState(""); // closed, or not a real link
  const [problem, setProblem] = useState("");
  const [busy, setBusy] = useState(false);
  const newest = useRef(0);

  const load = useCallback(async () => {
    const turn = ++newest.current;
    try {
      const answer = await api<Door | Table>(path);
      if (turn === newest.current) setTable(answer); // a slow, older answer must not replace a newer one
    } catch (error) {
      if (error instanceof ApiError && (error.status === 404 || error.status === 410)) setGone(error.message);
      else if (turn === newest.current) setProblem((error as Error).message);
    }
  }, [path]);

  useEffect(() => {
    load();
    const timer = setInterval(() => document.visibilityState === "visible" && load(), EVERY);
    return () => clearInterval(timer);
  }, [load]);

  /** Makes one change on the server, then shows what the server says. Returns whether it worked. */
  const change = useCallback(async (work: () => Promise<unknown>) => {
    setBusy(true);
    setProblem("");
    try {
      await work();
      return true;
    } catch (error) {
      setProblem((error as Error).message);
      return false;
    } finally {
      await load();
      setBusy(false);
    }
  }, [load]);

  function join(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const form = new FormData(e.currentTarget);
    change(() => api(`${path}/join`, "POST", { name: String(form.get("name")).trim(), ...readPerson(form) }));
  }

  if (gone)
    return (
      <main className="splash"><Mark size={64} /><h1>This table isn&apos;t open</h1><p>{gone}</p><Link className="button primary" href="/table">Start a new table</Link></main>
    );
  if (!table)
    return (
      <main className="splash">
        <Mark size={64} alive={!problem} /><p role="status">{problem || "Finding your table"}</p>
        {problem && <button className="primary" onClick={() => { setProblem(""); load(); }}>Try again</button>}
      </main>
    );
  if (isMember(table)) return <TableRoom table={table} path={path} busy={busy} problem={problem} change={change} />;

  return (
    <main className="table door">
      <header><Mark size={40} /><div><h1>{table.name}</h1><p className="sub">{table.host} invited you to order together in {table.city}.</p></div></header>
      {table.ordered || table.seats_left === 0 ? (
        <p className="notice">{table.ordered ? "This order is already placed." : "This table is full."}</p>
      ) : (
        <form className="fields" onSubmit={join}>
          <label htmlFor="name">Your name</label>
          <input id="name" name="name" maxLength={24} required autoComplete="given-name" />
          <PersonFields />
          <p className="fine">Only you see your diet, allergies and limit. The others see whether your dishes are fine, and what your share costs.</p>
          {problem && <p className="problem" role="alert">{problem}</p>}
          <button className="primary wide" disabled={busy}>{busy ? "Joining" : "Join the table"}</button>
        </form>
      )}
    </main>
  );
}
