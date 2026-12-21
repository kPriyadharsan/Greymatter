import { useCallback, useEffect, useState } from "react";
import { BRAND_STORAGE_KEYS } from "@/lib/brand";

export type Theme = "light" | "dark";

function getInitialTheme(): Theme {
  if (typeof window === "undefined") return "light";
  const stored =
    window.localStorage.getItem(BRAND_STORAGE_KEYS.theme) ??
    window.localStorage.getItem(BRAND_STORAGE_KEYS.legacyTheme);
  if (stored === "light" || stored === "dark") return stored;
  return window.matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light";
}

export function useTheme() {
  const [theme, setThemeState] = useState<Theme>(getInitialTheme);

  useEffect(() => {
    const root = document.documentElement;
    root.classList.toggle("dark", theme === "dark");
    window.localStorage.setItem(BRAND_STORAGE_KEYS.theme, theme);
    window.localStorage.removeItem(BRAND_STORAGE_KEYS.legacyTheme);
  }, [theme]);

  const toggleTheme = useCallback(() => {
    setThemeState((prev) => (prev === "dark" ? "light" : "dark"));
  }, []);

  return { theme, setTheme: setThemeState, toggleTheme };
}
