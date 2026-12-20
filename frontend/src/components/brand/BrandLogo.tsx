import { useId } from "react";
import { BRAND_NAME } from "../../config/brand";

export type BrandTheme = "auto" | "light" | "dark";
export type BrandVariant = "tile" | "plain";
export type BrandLockupSize = "compact" | "default" | "large";

export interface BrandIconProps {
  size?: number;
  variant?: BrandVariant;
  theme?: BrandTheme;
  className?: string;
  decorative?: boolean;
}

const HEAD_PATH =
  "M228 97 C207.2 90.7 176.5 71.7 147.6 71.7 C104.2 71.7 75.3 106.9 75.3 152.1 C75.3 196.4 113.2 218.1 149.4 252.4 C180.1 281.3 186.4 312.9 204.5 329.2 C219 341.8 237 346.4 256 346.4 C275 346.4 293 341.8 307.5 329.2 C325.6 312.9 331.9 281.3 362.6 252.4 C398.8 218.1 436.7 196.4 436.7 152.1 C436.7 106.9 407.8 71.7 364.4 71.7 C335.5 71.7 304.8 90.7 284 97 L284 192.8 L256 214.4 L228 192.8 Z";
const FOREHEAD_PATH = "M238.8 98.8 Q256 100.6 273.2 98.8 L273.2 188.2 L256 201.8 L238.8 188.2 Z";
const COLLAR_LEFT_PATH =
  "M196.4 336.4 C212.6 350 229.8 357.2 247 359 L247 440.3 L148.5 381.6 L189.1 359.9 Z";
const COLLAR_RIGHT_PATH =
  "M315.6 336.4 C299.4 350 282.2 357.2 265 359 L265 440.3 L363.5 381.6 L322.9 359.9 Z";

/**
 * Canonical Grey Matter vector mark matching public/favicon.svg and public/grey-matter-icon.svg.
 */
export function BrandIcon({
  size = 28,
  variant = "tile",
  theme = "auto",
  className = "",
  decorative = false,
}: BrandIconProps) {
  const uid = useId().replace(/:/g, "");
  const maskId = `gm-hm-${uid}`;
  const clipId = `gm-pc-${uid}`;

  const isTile = variant === "tile";
  const tileFill =
    theme === "dark" ? "#242A27" : theme === "light" ? "#1C201E" : "var(--brand-tile-bg, #1C201E)";
  const tileStroke =
    theme === "dark"
      ? "#3B453F"
      : theme === "light"
        ? "#1C201E"
        : "var(--brand-tile-border, #343D38)";
  const markFill = isTile
    ? "#F4F5F3"
    : theme === "dark"
      ? "#F4F5F3"
      : theme === "light"
        ? "#1C201E"
        : "var(--text)";
  const accentFill = isTile
    ? "#6EA085"
    : theme === "dark"
      ? "#6EA085"
      : theme === "light"
        ? "#3F6F58"
        : "var(--accent)";

  return (
    <svg
      xmlns="http://www.w3.org/2000/svg"
      viewBox="0 0 512 512"
      width={size}
      height={size}
      fill="none"
      className={className}
      role={decorative ? undefined : "img"}
      aria-label={decorative ? undefined : BRAND_NAME}
      aria-hidden={decorative ? true : undefined}
      style={{ display: "block", flexShrink: 0 }}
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
      {isTile && (
        <rect
          x="4"
          y="4"
          width="504"
          height="504"
          rx="110"
          fill={tileFill}
          stroke={tileStroke}
          strokeWidth="8"
        />
      )}
      <path d={HEAD_PATH} fill={markFill} mask={`url(#${maskId})`} />
      <path d={FOREHEAD_PATH} fill={accentFill} />
      <path d={COLLAR_LEFT_PATH} fill={markFill} />
      <path d={COLLAR_RIGHT_PATH} fill={markFill} />
      <g clipPath={`url(#${clipId})`} fill={markFill}>
        <rect x="110.5" y="138.5" width="66.9" height="22.6" />
        <rect x="334.6" y="138.5" width="66.9" height="22.6" />
      </g>
    </svg>
  );
}

export interface BrandLockupProps {
  size?: BrandLockupSize;
  variant?: BrandVariant;
  theme?: BrandTheme;
  tagline?: string;
  className?: string;
}

const LOCKUP_METRICS: Record<
  BrandLockupSize,
  { icon: number; fontSize: number; gap: number; letterSpacing: string; taglineSize: number }
> = {
  compact: { icon: 28, fontSize: 15, gap: 10, letterSpacing: "-0.02em", taglineSize: 11 },
  default: { icon: 34, fontSize: 18, gap: 11, letterSpacing: "-0.025em", taglineSize: 12 },
  large: { icon: 48, fontSize: 28, gap: 14, letterSpacing: "-0.03em", taglineSize: 13 },
};

/**
 * Icon + Grey Matter wordmark lockup for sidebar, headers, and auth/welcome screens.
 */
export function BrandLockup({
  size = "default",
  variant = "tile",
  theme = "auto",
  tagline,
  className = "",
}: BrandLockupProps) {
  const m = LOCKUP_METRICS[size];
  const textColor =
    theme === "dark" ? "#F4F5F3" : theme === "light" ? "#1C201E" : "var(--text)";
  const mutedColor =
    theme === "dark" ? "#8F9892" : theme === "light" ? "#626A65" : "var(--text-muted)";

  return (
    <span
      className={`brand-lockup ${className}`.trim()}
      style={{ display: "inline-flex", alignItems: "center", gap: m.gap, minWidth: 0 }}
    >
      <BrandIcon size={m.icon} variant={variant} theme={theme} decorative />
      <span style={{ display: "flex", flexDirection: "column", minWidth: 0, lineHeight: 1.15 }}>
        <span
          style={{
            color: textColor,
            fontSize: m.fontSize,
            fontWeight: 650,
            letterSpacing: m.letterSpacing,
            whiteSpace: "nowrap",
          }}
        >
          {BRAND_NAME}
        </span>
        {tagline && (
          <span
            style={{
              color: mutedColor,
              fontSize: m.taglineSize,
              fontWeight: 500,
              marginTop: 2,
              whiteSpace: "nowrap",
              overflow: "hidden",
              textOverflow: "ellipsis",
            }}
          >
            {tagline}
          </span>
        )}
      </span>
    </span>
  );
}

export interface BrandLogoProps {
  mode?: "icon" | "lockup";
  size?: BrandLockupSize;
  iconSize?: number;
  variant?: BrandVariant;
  theme?: BrandTheme;
  tagline?: string;
  className?: string;
}

/**
 * Unified Grey Matter brand component supporting icon-only and full lockup usage.
 */
export function BrandLogo({
  mode = "lockup",
  size = "default",
  iconSize,
  variant = "tile",
  theme = "auto",
  tagline,
  className,
}: BrandLogoProps) {
  if (mode === "icon") {
    return (
      <BrandIcon
        size={iconSize ?? LOCKUP_METRICS[size].icon}
        variant={variant}
        theme={theme}
        className={className}
      />
    );
  }
  return (
    <BrandLockup
      size={size}
      variant={variant}
      theme={theme}
      tagline={tagline}
      className={className}
    />
  );
}
