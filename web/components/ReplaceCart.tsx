"use client";
// Asks before a dish from another restaurant replaces the cart. The server refuses the change unless this said yes.
import { useEffect, useRef } from "react";
import { useApp } from "@/lib/store";

export default function ReplaceCart() {
  const { cart, replacing, answerReplace } = useApp();
  const dialog = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    if (replacing) dialog.current?.showModal();
    else dialog.current?.close();
  }, [replacing]);
  return (
    <dialog ref={dialog} className="replace" aria-labelledby="replace-title" onClose={() => answerReplace(false)}>
      {replacing && cart && (
        <>
          <h2 id="replace-title">Start a new cart?</h2>
          <p>One order can only come from one restaurant. {replacing.name} is from {replacing.restaurant}, so this removes your {cart.restaurant} cart:</p>
          <ul>{cart.items.map((i) => <li key={i.dish_id}>{i.quantity} × {i.name}</li>)}</ul>
          <footer>
            <button onClick={() => answerReplace(false)} autoFocus>Keep my cart</button>
            <button className="primary" onClick={() => answerReplace(true)}>Replace it</button>
          </footer>
        </>
      )}
    </dialog>
  );
}
