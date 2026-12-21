"use client";
import { useState } from "react";
import { Check, Eye, EyeOff } from "lucide-react";

type Props = { id: string; label: string; isNew?: boolean };

/** A password box with a show button. With isNew it also lists the rules. The server checks them all again. */
export default function PasswordField({ id, label, isNew = false }: Props) {
  const [shown, setShown] = useState(false);
  const [value, setValue] = useState("");
  const rules: [string, boolean | null][] = [
    ["8 or more characters", value.length >= 8],
    ["A letter and a number", /\p{L}/u.test(value) && /\d/.test(value)],
    ["Not a common password, and without the name in your email", null], // only the server can tell
  ];
  return (
    <>
      <label htmlFor={id}>{label}</label>
      <div className="secret">
        <input
          id={id} name={id} type={shown ? "text" : "password"} autoComplete={isNew ? "new-password" : "current-password"} required maxLength={200}
          pattern={isNew ? "(?=.*\\p{L})(?=.*\\d).{8,}" : undefined} title={isNew ? "8 or more characters, with a letter and a number" : undefined}
          aria-describedby={isNew ? `${id}-rules` : undefined} value={value} onChange={(e) => setValue(e.target.value)} autoCapitalize="none" spellCheck={false}
        />
        <button type="button" className="icon" aria-pressed={shown} aria-label={shown ? "Hide password" : "Show password"} onClick={() => setShown(!shown)}>
          {shown ? <EyeOff aria-hidden="true" /> : <Eye aria-hidden="true" />}
        </button>
      </div>
      {isNew && <ul className="needs" id={`${id}-rules`}>{rules.map(([rule, met]) => <li key={rule} className={met ? "met" : ""}><Check aria-hidden="true" />{rule}{met && <span className="hidden"> (done)</span>}</li>)}</ul>}
    </>
  );
}
