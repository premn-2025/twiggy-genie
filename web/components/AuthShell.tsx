// The frame around the login and sign-up forms, with a steel tiffin box.
export default function AuthShell({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <main className="auth">
      <div className="poster">
        <p className="brand">Twiggy Genie</p>
        <svg viewBox="0 0 320 360" role="img" aria-label="A steel tiffin box with three tiers">
          <defs>
            <linearGradient id="steel" x1="0" x2="1">
              <stop offset="0" stopColor="#fffaf0" />
              <stop offset="1" stopColor="#c9c2b8" />
            </linearGradient>
          </defs>
          <ellipse cx="172" cy="336" rx="126" ry="14" fill="#c98a00" />
          <path d="M62 318V104q0-64 98-64t98 64v214" fill="none" stroke="#7a1710" strokeWidth="12" />
          <rect x="128" y="24" width="64" height="24" rx="12" fill="#d62f1f" />
          {[108, 178, 248].map((y) => (
            <g key={y}>
              <rect x="74" y={y} width="172" height="66" rx="12" fill="url(#steel)" />
              <path d={`M206 ${y}h28q12 0 12 12v42q0 12-12 12h-28z`} fill="#a89f94" opacity=".45" />
              <rect x="74" y={y} width="172" height="10" rx="5" fill="#8f867b" />
              <rect x="92" y={y + 20} width="8" height="34" rx="4" fill="#fff" />
            </g>
          ))}
          <path d="M80 108q6-34 80-34t80 34z" fill="url(#steel)" />
          <circle cx="160" cy="70" r="9" fill="#8f867b" />
          <rect x="54" y="312" width="212" height="14" rx="7" fill="#7a1710" />
        </svg>
        <p className="promise">Order by chatting. Genie checks every dish against your diet and allergies.</p>
      </div>
      <div className="form">
        <h1>{title}</h1>
        {children}
      </div>
    </main>
  );
}
