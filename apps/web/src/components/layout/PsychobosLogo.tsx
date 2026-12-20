import { useId } from "react";
import { cn } from "@/lib/format";

interface PsychobosLogoProps {
  className?: string;
  size?: "sm" | "md" | "lg";
}

const sizeClasses = {
  sm: "h-7 w-7",
  md: "h-8 w-8",
  lg: "h-10 w-10",
} as const;

const HEAD_PATH =
  "M228 97 C207.2 90.7 176.5 71.7 147.6 71.7 C104.2 71.7 75.3 106.9 75.3 152.1 C75.3 196.4 113.2 218.1 149.4 252.4 C180.1 281.3 186.4 312.9 204.5 329.2 C219 341.8 237 346.4 256 346.4 C275 346.4 293 341.8 307.5 329.2 C325.6 312.9 331.9 281.3 362.6 252.4 C398.8 218.1 436.7 196.4 436.7 152.1 C436.7 106.9 407.8 71.7 364.4 71.7 C335.5 71.7 304.8 90.7 284 97 L284 192.8 L256 214.4 L228 192.8 Z";
const FOREHEAD_PATH = "M238.8 98.8 Q256 100.6 273.2 98.8 L273.2 188.2 L256 201.8 L238.8 188.2 Z";
const COLLAR_LEFT_PATH =
  "M196.4 336.4 C212.6 350 229.8 357.2 247 359 L247 440.3 L148.5 381.6 L189.1 359.9 Z";
const COLLAR_RIGHT_PATH =
  "M315.6 336.4 C299.4 350 282.2 357.2 265 359 L265 440.3 L363.5 381.6 L322.9 359.9 Z";

/**
 * Centralized Grey Matter brand mark component (keeps original export name for import compatibility).
 */
export function PsychobosLogo({ className, size = "md" }: PsychobosLogoProps) {
  const uid = useId().replace(/:/g, "");
  const maskId = `gm-hm-${uid}`;
  const clipId = `gm-pc-${uid}`;

  return (
    <svg
      xmlns="http://www.w3.org/2000/svg"
      viewBox="0 0 512 512"
      fill="none"
      role="img"
      aria-label="Grey Matter"
      className={cn("shrink-0", sizeClasses[size], className)}
    >
      <defs>
        <mask id={maskId}>
          <rect width="512" height="512" fill="#fff" />
          <circle cx="144" cy="149.8" r="49.7" fill="#000" />
          <circle cx="368" cy="149.8" r="49.7" fill="#000" />
        </mask>
        <clipPath id={clipId}>
          <circle cx="144" cy="149.8" r="33.4" />
          <circle cx="368" cy="149.8" r="33.4" />
        </clipPath>
      </defs>
      <rect x="4" y="4" width="504" height="504" rx="110" fill="#1C201E" stroke="#343D38" strokeWidth="8" />
      <path d={HEAD_PATH} fill="#F4F5F3" mask={`url(#${maskId})`} />
      <path d={FOREHEAD_PATH} fill="#6EA085" />
      <path d={COLLAR_LEFT_PATH} fill="#F4F5F3" />
      <path d={COLLAR_RIGHT_PATH} fill="#F4F5F3" />
      <g clipPath={`url(#${clipId})`} fill="#F4F5F3">
        <rect x="110.5" y="138.5" width="66.9" height="22.6" />
        <rect x="334.6" y="138.5" width="66.9" height="22.6" />
      </g>
    </svg>
  );
}
