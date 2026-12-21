// The Twiggy Genie mark: a wisp rising from a bowl and ending in a leaf.
export function Mark({ size = 36, alive = false }: { size?: number; alive?: boolean }) {
  return (
    <svg className={alive ? "mark alive" : "mark"} width={size} height={size} viewBox="0 0 40 40" aria-hidden="true">
      <rect width="40" height="40" rx="12" fill="#24211E" />
      <path d="M8 23h24a12 11 0 0 1-24 0Z" fill="#F36B32" />
      <path d="M15 36h10" stroke="#F36B32" strokeWidth="2.4" strokeLinecap="round" />
      <g className="wisp">
        <path d="M20 20c-6-3.500 4-6 .5-10" fill="none" stroke="#FAF8F4" strokeWidth="2.300" strokeLinecap="round" />
        <path d="M20.300 10.500C20 6 24 4 28.500 4.500 28.800 9 25 12 20.300 10.500Z" fill="#7FC09A" />
      </g>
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
