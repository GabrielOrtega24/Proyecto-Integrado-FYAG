import { createContext, useContext, useEffect, useState, type ReactNode } from "react";

type ThemePreference = "light" | "dark" | "auto";
const AppearanceContext = createContext<{
  preference: ThemePreference;
  theme: "light" | "dark";
  setTheme: (theme: ThemePreference) => void;
}>({ preference: "auto", theme: "light", setTheme() {} });

const appearanceKey = "fyag.appearance.v1";
const darkScheme = "(prefers-color-scheme: dark)";

function readTheme(): ThemePreference {
  try {
    const stored = localStorage.getItem(appearanceKey);
    if (stored === "light" || stored === "dark") return stored;
  } catch {
    // La preferencia del sistema sigue disponible.
  }
  return "auto";
}

export function useAppearance() {
  return useContext(AppearanceContext);
}

export function AppearanceProvider({ children }: { children: ReactNode }) {
  const [preference, setPreference] = useState(readTheme);
  const [systemDark, setSystemDark] = useState(() => matchMedia(darkScheme).matches);
  const theme = preference === "auto" ? (systemDark ? "dark" : "light") : preference;

  useEffect(() => {
    const scheme = matchMedia(darkScheme);
    const syncTheme = (event: MediaQueryListEvent) => setSystemDark(event.matches);
    const syncPreference = (event: StorageEvent) => {
      if (event.key === appearanceKey || event.key === null) setPreference(readTheme());
    };
    scheme.addEventListener("change", syncTheme);
    window.addEventListener("storage", syncPreference);
    return () => {
      scheme.removeEventListener("change", syncTheme);
      window.removeEventListener("storage", syncPreference);
    };
  }, []);

  function selectTheme(next: ThemePreference) {
    setPreference(next);
    try {
      localStorage.setItem(appearanceKey, next);
    } catch {
      // El tema sigue activo durante esta visita.
    }
  }

  return <AppearanceContext.Provider value={{ preference, theme, setTheme: selectTheme }}>{children}</AppearanceContext.Provider>;
}
