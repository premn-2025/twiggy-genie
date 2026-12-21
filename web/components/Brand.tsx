// The Twiggy Genie symbol: a genie's wisp rising from a bowl. app/icon.svg is the same drawing.
export function Mark({ size = 36, alive = false }: { size?: number; alive?: boolean }) {
  return (
    <svg className={alive ? "mark alive" : "mark"} width={size} height={size} viewBox="0 0 40 40" aria-hidden="true">
      <rect width="40" height="40" rx="12" fill="#24211E" />
      <path d="M7 22h26a13 12 0 0 1-26 0Z" fill="#F36B32" />
      <path className="wisp" d="M20 18.500c-6.500-3.500 5.500-6 0-11.500" fill="none" stroke="#FAF8F4" strokeWidth="3" strokeLinecap="round" />
    </svg>
  );
}

export function Logo({ compact = false }: { compact?: boolean }) {
  return (
    <span className="logo">
      <Mark />
      {!compact && <b>Twiggy <i>Genie</i></b>}
    </span>
  );
}
