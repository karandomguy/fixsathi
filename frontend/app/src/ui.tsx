// Small presentational pieces: brand mark and a minimal stroke icon set (no icon library).
import type { ReactNode } from "react";

export function BrandMark({ size = 28 }: { size?: number }) {
  // A three-blade fan inside a rounded square: the outdoor fan the product is built around.
  return (
    <svg width={size} height={size} viewBox="0 0 32 32" aria-hidden="true" className="brandmark">
      <rect width="32" height="32" rx="8" fill="var(--accent)" />
      <g fill="var(--accent-ink)" transform="translate(16 16)">
        {[0, 120, 240].map((r) => (
          <path key={r} transform={`rotate(${r})`} d="M0 -1.6 C 2.6 -3.2 3.6 -7.6 1.2 -10.4 C -1.4 -9.6 -2.4 -5.4 -1.4 -1.4 Z" />
        ))}
        <circle r="2.1" />
      </g>
    </svg>
  );
}

export function Brand({ sub }: { sub?: string }) {
  return (
    <span className="brand">
      <BrandMark />
      <span className="brand-name">FixSathi</span>
      {sub && <span className="brand-sub">{sub}</span>}
    </span>
  );
}

const PATHS: Record<string, ReactNode> = {
  mic: <><rect x="9" y="3" width="6" height="11" rx="3" /><path d="M5 11a7 7 0 0 0 14 0M12 18v3" /></>,
  pause: <path d="M9 5v14M15 5v14" />,
  play: <path d="M7 5l12 7-12 7z" />,
  stop: <rect x="6" y="6" width="12" height="12" rx="2" />,
  shield: <><path d="M12 3l8 3v6c0 4.5-3.4 8.2-8 9-4.6-.8-8-4.5-8-9V6z" /><path d="M12 8v5M12 16.5v.01" /></>,
  bolt: <path d="M13 2L4 14h7l-1 8 9-12h-7z" />,
  flame: <path d="M12 3c1 4 5 5.5 5 10a5 5 0 0 1-10 0c0-2.5 1.4-3.8 2.5-5 .3 1.6 1 2.6 2 3 0-3 .5-5.5.5-8z" />,
  eye: <><path d="M2 12s3.6-7 10-7 10 7 10 7-3.6 7-10 7S2 12 2 12z" /><circle cx="12" cy="12" r="3" /></>,
  doc: <><path d="M6 2h8l4 4v16H6z" /><path d="M14 2v4h4M9 12h6M9 16h6" /></>,
  check: <path d="M5 12.5l4.5 4.5L19 7.5" />,
  x: <path d="M6 6l12 12M18 6L6 18" />,
  clock: <><circle cx="12" cy="12" r="9" /><path d="M12 7v5l3 2" /></>,
  wifiOff: <><path d="M3 3l18 18M8.5 16.5a5 5 0 0 1 7 0M5 12.6a10 10 0 0 1 4.2-2.4M19 12.6a10 10 0 0 0-3-2M2 8.8a15 15 0 0 1 4.3-2.6M22 8.8A15 15 0 0 0 11 5" /><path d="M12 20h.01" /></>,
  user: <><circle cx="12" cy="8" r="4" /><path d="M4 21a8 8 0 0 1 16 0" /></>,
  arrowUp: <path d="M7 17L17 7M8 7h9v9" />,
  pin: <><path d="M12 21s-7-6.2-7-12a7 7 0 0 1 14 0c0 5.8-7 12-7 12z" /><circle cx="12" cy="9" r="2.5" /></>,
};

export function Icon({ name, size = 18, className }: { name: keyof typeof PATHS | string; size?: number; className?: string }) {
  return (
    <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8"
         strokeLinecap="round" strokeLinejoin="round" aria-hidden="true" className={className}>
      {PATHS[name]}
    </svg>
  );
}

/** "uF" -> "µF", "ohm" -> "Ω" for display only. */
export function unit(u: string): string {
  return ({ uF: "µF", ohm: "Ω", kohm: "kΩ" } as Record<string, string>)[u] ?? u;
}

export function humanize(key: string): string {
  const s = key.replace(/_/g, " ");
  return s.charAt(0).toUpperCase() + s.slice(1);
}
