/**
 * Shell services the apps use (DASH-UX-004): an Esc stack (the detail pane closes on Esc after overlays), app-specific
 * single keys (`n`, `v`, `i`), the extra honesty fact an app adds to the one devbar line, and a transient strip toast.
 */
import { createContext, useContext, useEffect, useMemo, useRef, useState, type ReactNode } from "react";

export interface Fact {
  label: string;
  text: string;
}

interface Shell {
  pushEscape: (fn: () => void) => () => void;
  popEscape: () => boolean;
  setAppKeys: (keys: Record<string, () => void> | null) => void;
  appKey: (key: string) => boolean;
  fact: Fact | null;
  setFact: (f: Fact | null) => void;
  toast: string | null;
  setToast: (t: string | null) => void;
  /** Number + <GO> on the command line: the current app resolves it (action / tab / row). */
  setJump: (fn: ((n: number) => boolean) | null) => void;
  jump: (n: number) => boolean;
  /** Focus the command line (optionally pre-filled, e.g. the digit that was typed). */
  setCommandFocus: (fn: ((initial?: string) => void) | null) => void;
  focusCommand: (initial?: string) => void;
}

const noop = () => {};
const Ctx = createContext<Shell>({
  pushEscape: () => noop,
  popEscape: () => false,
  setAppKeys: noop,
  appKey: () => false,
  fact: null,
  setFact: noop,
  toast: null,
  setToast: noop,
  setJump: noop,
  jump: () => false,
  setCommandFocus: noop,
  focusCommand: noop,
});

export function ShellProvider({ children }: { children: ReactNode }) {
  const esc = useRef<(() => void)[]>([]);
  const keys = useRef<Record<string, () => void> | null>(null);
  const jumpRef = useRef<((n: number) => boolean) | null>(null);
  const cmdRef = useRef<((initial?: string) => void) | null>(null);
  const [fact, setFact] = useState<Fact | null>(null);
  const [toast, setToast] = useState<string | null>(null);
  useEffect(() => {
    if (!toast) return;
    const t = setTimeout(() => setToast(null), 1600);
    return () => clearTimeout(t);
  }, [toast]);
  const value = useMemo<Shell>(
    () => ({
      pushEscape: (fn) => {
        esc.current.push(fn);
        return () => {
          esc.current = esc.current.filter((f) => f !== fn);
        };
      },
      popEscape: () => {
        const fn = esc.current.at(-1);
        if (!fn) return false;
        fn();
        return true;
      },
      setAppKeys: (k) => {
        keys.current = k;
      },
      appKey: (k) => {
        const fn = keys.current?.[k];
        if (!fn) return false;
        fn();
        return true;
      },
      fact,
      setFact,
      toast,
      setToast,
      setJump: (fn) => {
        jumpRef.current = fn;
      },
      jump: (n) => jumpRef.current?.(n) ?? false,
      setCommandFocus: (fn) => {
        cmdRef.current = fn;
      },
      focusCommand: (initial) => cmdRef.current?.(initial),
    }),
    [fact, toast],
  );
  return <Ctx.Provider value={value}>{children}</Ctx.Provider>;
}

export const useShell = () => useContext(Ctx);

/** Esc runs `fn` while `active` (after the overlays: help, palette, raw record). */
export function useEscape(fn: (() => void) | null | undefined, active = true) {
  const { pushEscape } = useShell();
  const ref = useRef(fn);
  ref.current = fn;
  useEffect(() => {
    if (!active || !ref.current) return;
    return pushEscape(() => ref.current?.());
  }, [active, pushEscape, fn === null || fn === undefined]); // eslint-disable-line react-hooks/exhaustive-deps
}

/** The app's own single keys (`n` new, `v` next view, `i` info) while it is mounted. */
export function useAppKeys(keys: Record<string, () => void>) {
  const { setAppKeys } = useShell();
  const ref = useRef(keys);
  ref.current = keys;
  const sig = Object.keys(keys).sort().join(",");
  useEffect(() => {
    const proxy = Object.fromEntries(sig.split(",").filter(Boolean).map((k) => [k, () => ref.current[k]?.()]));
    setAppKeys(proxy);
    return () => setAppKeys(null);
  }, [sig, setAppKeys]);
}

/** An honesty fact this app adds to the devbar line (e.g. EXPLORATION, toy runs only). */
export function useFact(f: Fact | null) {
  const { setFact } = useShell();
  const label = f?.label ?? null;
  const text = f?.text ?? null;
  useEffect(() => {
    setFact(label && text ? { label, text } : null);
    return () => setFact(null);
  }, [label, text, setFact]);
}
