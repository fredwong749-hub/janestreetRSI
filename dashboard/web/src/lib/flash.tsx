/**
 * Flash on change (incr_dom ts_gui: "cells flash when they change"): a live value that differs from the one
 * previously rendered gets the `.flash` class (a 0.9 s background transition from the Kado accent), restarted on
 * every further change. The first render never flashes.
 */
import { useRef, type ReactNode } from "react";
import { cellText } from "./format";

/** Stable comparison key for a cell value (numbers, strings, null, plain objects). */
export function flashKey(v: unknown): string {
  if (v === null || v === undefined) return "∅";
  if (typeof v === "object") {
    try {
      return JSON.stringify(v);
    } catch {
      return String(v);
    }
  }
  return `${typeof v}:${String(v)}`;
}

/**
 * Pure change tracker: remembers the last key per id and returns a counter that increments on every change
 * (0 = never changed since first seen). Used by tables (id = row id + column id) and by single values.
 */
export class ChangeTracker {
  private last = new Map<string, string>();
  private count = new Map<string, number>();
  observe(id: string, value: unknown): number {
    const k = flashKey(value);
    const prev = this.last.get(id);
    // first sight, or the first value after "no value yet" (loading), never flashes
    if (prev === undefined || prev === "∅") {
      this.last.set(id, k);
      this.count.set(id, 0);
      return 0;
    }
    if (prev !== k) {
      this.last.set(id, k);
      this.count.set(id, (this.count.get(id) ?? 0) + 1);
    }
    return this.count.get(id) ?? 0;
  }
  reset(): void {
    this.last.clear();
    this.count.clear();
  }
}

/** Hook: change counter for one value (0 until it first changes). */
export function useChangeCount(value: unknown): number {
  const t = useRef<ChangeTracker | null>(null);
  if (!t.current) t.current = new ChangeTracker();
  return t.current.observe("v", value);
}

/** Wrap a live value: re-keys the span on change so the CSS animation restarts. */
export function Flash({ value, children, className = "" }: { value: unknown; children?: ReactNode; className?: string }) {
  const n = useChangeCount(value);
  return (
    <span key={n} className={`${n > 0 ? "flash" : ""} ${className}`} data-flash={n > 0 ? n : undefined}>
      {children ?? cellText(value)}
    </span>
  );
}
