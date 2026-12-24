/** Percent change from a baseline value. `null` when baseline is zero (undefined %). */
export function percentDelta(current: number, previous: number): number | null {
  if (previous === 0) return current === 0 ? 0 : null;
  return ((current - previous) / Math.abs(previous)) * 100;
}

export type DeltaTone = "success" | "danger" | "default";

/** For expense-like metrics, an increase is bad (danger). For income/net/set-aside, increase is good. */
export function deltaTone(delta: number | null, invert = false): DeltaTone {
  if (delta === null || delta === 0) return "default";
  const upIsGood = !invert;
  if (delta > 0) return upIsGood ? "success" : "danger";
  return upIsGood ? "danger" : "success";
}

export function formatDeltaPercent(delta: number | null): string | null {
  if (delta === null) return null;
  const sign = delta > 0 ? "+" : "";
  return `${sign}${delta.toFixed(0)}%`;
}
