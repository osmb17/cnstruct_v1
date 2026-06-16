import type { SVGProps } from "react";

/**
 * CNSTRUCT mark — a bent reinforcing bar inside a square.
 * `dark` flips it to a light tile so it stays visible on charcoal surfaces.
 */
export function BrandMark({
  dark = false,
  className = "",
  ...props
}: SVGProps<SVGSVGElement> & { dark?: boolean }) {
  const tile = dark ? "#c8ccd1" : "#141414";
  const stroke = dark ? "#141414" : "#c8ccd1";
  return (
    <svg
      viewBox="0 0 32 32"
      fill="none"
      className={className}
      aria-hidden="true"
      {...props}
    >
      <rect width="32" height="32" rx="7" fill={tile} />
      {/* a 'C' / hooked bar drawn as rebar */}
      <path
        d="M22 9.5h-7.5a5 5 0 0 0-5 5v3a5 5 0 0 0 5 5H22"
        stroke={stroke}
        strokeWidth="2.4"
        strokeLinecap="round"
      />
      <circle cx="22" cy="9.5" r="1.7" fill={stroke} />
      <circle cx="22" cy="22.5" r="1.7" fill={stroke} />
    </svg>
  );
}

export function Wordmark({
  dark = false,
  className = "",
}: {
  dark?: boolean;
  className?: string;
}) {
  return (
    <span
      className={`inline-flex items-center gap-2.5 font-semibold tracking-tight ${className}`}
    >
      <BrandMark dark={dark} className="h-7 w-7" />
      <span
        className={`text-[1.05rem] font-bold tracking-[0.02em] ${
          dark ? "text-white" : "text-ink"
        }`}
      >
        CNSTRUCT
      </span>
    </span>
  );
}

export function AppleIcon({ className = "", ...props }: SVGProps<SVGSVGElement>) {
  return (
    <svg viewBox="0 0 24 24" fill="currentColor" className={className} aria-hidden="true" {...props}>
      <path d="M16.365 1.43c0 1.14-.42 2.2-1.12 3.01-.78.9-2.06 1.6-3.1 1.52-.13-1.1.43-2.27 1.1-3.02.76-.86 2.1-1.5 3.12-1.51zM20.5 17.06c-.55 1.27-.81 1.83-1.52 2.95-.99 1.57-2.39 3.52-4.12 3.53-1.54.02-1.93-1-4.02-.99-2.08.01-2.52 1.01-4.06.99-1.74-.01-3.06-1.78-4.05-3.34-2.77-4.37-3.06-9.5-1.35-12.23 1.21-1.94 3.13-3.08 4.93-3.08 1.84 0 2.99 1.01 4.51 1.01 1.47 0 2.37-1.01 4.5-1.01 1.6 0 3.3.87 4.51 2.38-3.96 2.17-3.32 7.83.14 8.96z" />
    </svg>
  );
}

export function WindowsIcon({ className = "", ...props }: SVGProps<SVGSVGElement>) {
  return (
    <svg viewBox="0 0 24 24" fill="currentColor" className={className} aria-hidden="true" {...props}>
      <path d="M3 5.1 10.4 4v7.3H3zM10.4 12.7V20L3 18.9v-6.2zM11.3 3.86 21 2.5v8.8h-9.7zM21 12.7v8.8l-9.7-1.36V12.7z" />
    </svg>
  );
}

export function Check({ className = "", ...props }: SVGProps<SVGSVGElement>) {
  return (
    <svg viewBox="0 0 20 20" fill="none" className={className} aria-hidden="true" {...props}>
      <path d="M4 10.5 8 14.5 16 6" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  );
}

export function ArrowRight({ className = "", ...props }: SVGProps<SVGSVGElement>) {
  return (
    <svg viewBox="0 0 20 20" fill="none" className={className} aria-hidden="true" {...props}>
      <path d="M4 10h12M11 5l5 5-5 5" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  );
}

export function Clock({ className = "", ...props }: SVGProps<SVGSVGElement>) {
  return (
    <svg viewBox="0 0 24 24" fill="none" className={className} aria-hidden="true" {...props}>
      <circle cx="12" cy="12" r="9" stroke="currentColor" strokeWidth="1.6" />
      <path d="M12 7v5l3.5 2" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  );
}

export function AlertTriangle({ className = "", ...props }: SVGProps<SVGSVGElement>) {
  return (
    <svg viewBox="0 0 24 24" fill="none" className={className} aria-hidden="true" {...props}>
      <path d="M12 4 2.5 20.5h19L12 4Z" stroke="currentColor" strokeWidth="1.6" strokeLinejoin="round" />
      <path d="M12 10v4.5" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" />
      <circle cx="12" cy="17.6" r="0.5" fill="currentColor" stroke="currentColor" />
    </svg>
  );
}

export function Users({ className = "", ...props }: SVGProps<SVGSVGElement>) {
  return (
    <svg viewBox="0 0 24 24" fill="none" className={className} aria-hidden="true" {...props}>
      <circle cx="9" cy="8" r="3.2" stroke="currentColor" strokeWidth="1.6" />
      <path d="M3.5 19c0-3 2.5-5 5.5-5s5.5 2 5.5 5" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" />
      <path d="M16 5.2A3.2 3.2 0 0 1 16 11.4M17.5 14.2c2.3.4 4 2.3 4 4.8" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" />
    </svg>
  );
}
