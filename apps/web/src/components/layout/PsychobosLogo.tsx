import psychobosLogo from "@/assets/psychobos-logo.jpg";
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

/**
 * Centralized PSYCHOBOS logo component.
 * Preserves the original uploaded logo aspect ratio without distortion or cropping.
 */
export function PsychobosLogo({ className, size = "md" }: PsychobosLogoProps) {
  return (
    <img
      src={psychobosLogo}
      alt="PSYCHOBOS"
      className={cn(
        "shrink-0 rounded-md object-contain mix-blend-multiply dark:invert dark:mix-blend-screen",
        sizeClasses[size],
        className,
      )}
    />
  );
}
