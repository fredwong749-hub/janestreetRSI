import { createContext, useContext, useEffect, type ReactNode } from "react";
import type { Mode } from "./palette";

/**
 * DASH-UX-004 (Bloomberg amendment): ONE theme — pure black. There is no light theme and no toggle; `mode` stays in
 * the context so chart code that asks for it keeps working (always "dark").
 */
const Ctx = createContext<{ mode: Mode; toggle: () => void; setMode: (m: Mode) => void }>({
  mode: "dark",
  toggle: () => {},
  setMode: () => {},
});

export function ThemeProvider({ children }: { children: ReactNode; initial?: Mode }) {
  useEffect(() => {
    document.documentElement.dataset.theme = "dark";
  }, []);
  return <Ctx.Provider value={{ mode: "dark", toggle: () => {}, setMode: () => {} }}>{children}</Ctx.Provider>;
}

export const useTheme = () => useContext(Ctx);
