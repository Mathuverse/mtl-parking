// API types and small helpers shared by the pages.

export type Status =
  | "no_stopping" | "no_parking" | "reserved" | "unknown" | "paid" | "limited" | "allowed" | "no_signs";

export type UserClass = "resident_permit" | "disabled";

export interface RuleLabel {
  action: "no_stopping" | "no_parking" | "parking" | "modifier";
  schedules?: { days?: string[]; windows?: [string, string][] }[];
  season?: [string, string];
  school_days?: boolean;
  max_minutes?: number;
  exempt?: string[];
  reserved_for?: string[];
  permit_zone?: string;
  paid?: boolean;
  vehicle?: string;
  side?: string;
}

export interface SignDetail {
  sign_id: number;
  code: string | null;
  text: string;
  plates: string[];
  rule: RuleLabel | null;
  unparsed_reason: string | null;
  pole_id: number | null;
  arrow: number | null;
  in_force: boolean;
  effect: Status | null;
}

export interface Answer {
  stretch_id: number;
  segment_id: number;
  street: string | null;
  borough: string | null;
  side: string | null;
  length_m: number;
  distance_m: number | null;
  status: Status;
  max_minutes: number | null;
  until: string | null;
  next_status: Status | null;
  next_max_minutes: number | null;
  allowed_minutes: number | null; // null: may not park; -1: nothing changes within the horizon
  notes: string[];
  signs: SignDetail[];
  geometry: GeoJSON.LineString | null;
}

export interface Meta {
  build: number;
  built_at: string | null;
  signs_dated: string | null;
  attribution: string;
  disclaimer: { fr: string; en: string };
  source: string;
  stats: Record<string, number>;
}

export class ApiError extends Error {
  constructor(public status: number, message: string) {
    super(message);
  }
}

export async function api<T>(path: string, signal?: AbortSignal): Promise<T> {
  const r = await fetch(path, { signal, headers: { Accept: "application/json" } });
  if (!r.ok) {
    let detail = r.statusText;
    try {
      detail = ((await r.json()) as { detail?: string }).detail ?? detail;
    } catch { /* not JSON */ }
    throw new ApiError(r.status, detail);
  }
  return (await r.json()) as T;
}

export const TZ = "America/Toronto";
export const PARKABLE: Status[] = ["allowed", "limited", "paid"];

/** Montréal wall-clock parts of an instant. */
export function mtlParts(d: Date) {
  const f = new Intl.DateTimeFormat("en-CA", {
    timeZone: TZ, year: "numeric", month: "2-digit", day: "2-digit", hour: "2-digit", minute: "2-digit", hourCycle: "h23",
  });
  const p = Object.fromEntries(f.formatToParts(d).map((x) => [x.type, x.value]));
  return { date: `${p.year}-${p.month}-${p.day}`, time: `${p.hour}:${p.minute}` };
}

/** A Montréal wall-clock time as the API expects it (no offset: read as Montréal time). */
export function mtlLocal(d: Date): string {
  const { date, time } = mtlParts(d);
  return `${date}T${time}`;
}

export function addDays(isoDate: string, days: number): string {
  const d = new Date(`${isoDate}T12:00:00Z`);
  d.setUTCDate(d.getUTCDate() + days);
  return d.toISOString().slice(0, 10);
}

export type Preset = "now" | "plus1h" | "tonight" | "tomorrow8" | "custom";

/** The `at` parameter for a time preset; "now" sends nothing so the server uses its clock. */
export function atFor(preset: Preset, custom: string, now = new Date()): string | null {
  const today = mtlParts(now).date;
  switch (preset) {
    case "now": return null;
    case "plus1h": return mtlLocal(new Date(now.getTime() + 3600_000));
    case "tonight": return `${today}T20:00`;
    case "tomorrow8": return `${addDays(today, 1)}T08:00`;
    case "custom": return custom || null;
  }
}

export function query(params: Record<string, string | number | null | undefined | string[]>): string {
  const q = new URLSearchParams();
  for (const [k, v] of Object.entries(params)) {
    if (v === null || v === undefined || v === "") continue;
    if (Array.isArray(v)) v.forEach((x) => q.append(k, x));
    else q.set(k, String(v));
  }
  const s = q.toString();
  return s ? `?${s}` : "";
}

export interface PaidPeriod { days: number[]; start: string; end: string }
export interface PaidRegulation { code: string; type: string; text: string; season: [string, string]; periods: PaidPeriod[] }
export interface PaidPlace {
  id: string;
  street: string | null;
  lot: boolean;
  disabled: boolean;
  rate_cents: number | null;
  max_cents: number | null;
  max_hours: number | null;
  paid_now: boolean;
  banned_now: string | null;
  paid_hours: PaidPeriod[];
  bans: PaidRegulation[];
  other: string[]; // regulation texts not evaluated
}
