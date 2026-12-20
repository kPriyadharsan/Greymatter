import { useEffect, useState } from "react";
import { BRAND_STORAGE_KEYS } from "../config/brand";

export type Theme = "light" | "dark";

export function useTheme() {
  const [theme, setTheme] = useState<Theme>(() => {
    if (typeof window === "undefined") return "light";
    return document.documentElement.classList.contains("dark") ? "dark" : "light";
  });

  useEffect(() => {
    document.documentElement.classList.toggle("dark", theme === "dark");
    try {
      localStorage.setItem(BRAND_STORAGE_KEYS.theme, theme);
      if (localStorage.getItem(BRAND_STORAGE_KEYS.legacyTheme) !== null) {
        localStorage.removeItem(BRAND_STORAGE_KEYS.legacyTheme);
      }
    } catch {
      // Ignore storage errors in restricted browsing modes.
    }
  }, [theme]);

  return {
    theme,
    toggleTheme: () => setTheme((prev) => (prev === "dark" ? "light" : "dark")),
  };
}
