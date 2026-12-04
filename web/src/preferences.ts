/** Browser-local filter defaults. The server stores no user preferences. */

import type { RoomKind } from "./types";

export interface Preferences {
  campuses: number[];
  buildings: number[];
  durationMinutes: number;
  requireClassAfter: boolean;
  minFreeAfterMinutes: number;
  maxOccupancy: number | null;
  roomKind: RoomKind;
  minSeats: number | null;
}

export const PREFERENCES_KEY = "sjtu-room-scout.preferences.v1";

export const DEFAULT_PREFERENCES: Preferences = {
  // An empty campus list means every campus; the UI exposes this as “全部校区”.
  campuses: [],
  buildings: [],
  durationMinutes: 120,
  requireClassAfter: true,
  minFreeAfterMinutes: 20,
  maxOccupancy: null,
  roomKind: "any",
  minSeats: null,
};

interface StorageLike {
  getItem(key: string): string | null;
  setItem(key: string, value: string): void;
}

function numberArray(value: unknown): number[] | null {
  if (!Array.isArray(value)) return null;
  if (!value.every((item) => Number.isInteger(item) && item >= 0)) return null;
  return value as number[];
}

function integerIn(value: unknown, low: number, high: number): number | null {
  if (!Number.isInteger(value)) return null;
  const number = value as number;
  return number >= low && number <= high ? number : null;
}

function optionalInteger(value: unknown, low: number, high: number): number | null {
  if (value === null || value === undefined) return null;
  return Number.isInteger(value) &&
    (value as number) >= low &&
    (value as number) <= high
    ? (value as number)
    : null;
}

function isRoomKind(value: unknown): value is RoomKind {
  return value === "any" || value === "study" || value === "plain";
}

/** Merge a stored document with safe defaults; any bad field falls back alone. */
export function readPreferences(value: unknown): Preferences {
  if (!value || typeof value !== "object") return { ...DEFAULT_PREFERENCES };
  const raw = value as Record<string, unknown>;
  return {
    campuses: numberArray(raw.campuses) ?? DEFAULT_PREFERENCES.campuses,
    buildings: numberArray(raw.buildings) ?? DEFAULT_PREFERENCES.buildings,
    durationMinutes:
      integerIn(raw.durationMinutes, 15, 480) ?? DEFAULT_PREFERENCES.durationMinutes,
    requireClassAfter:
      typeof raw.requireClassAfter === "boolean"
        ? raw.requireClassAfter
        : DEFAULT_PREFERENCES.requireClassAfter,
    minFreeAfterMinutes:
      integerIn(raw.minFreeAfterMinutes, 0, 240) ??
      DEFAULT_PREFERENCES.minFreeAfterMinutes,
    maxOccupancy: optionalInteger(raw.maxOccupancy, 0, 500),
    roomKind: isRoomKind(raw.roomKind) ? raw.roomKind : DEFAULT_PREFERENCES.roomKind,
    minSeats: optionalInteger(raw.minSeats, 0, 1000),
  };
}

function browserStorage(): StorageLike | null {
  try {
    return globalThis.localStorage ?? null;
  } catch {
    return null;
  }
}

export function loadPreferences(storage: StorageLike | null = browserStorage()): Preferences {
  if (!storage) return { ...DEFAULT_PREFERENCES };
  try {
    const raw = storage.getItem(PREFERENCES_KEY);
    if (!raw) return { ...DEFAULT_PREFERENCES };
    return readPreferences(JSON.parse(raw) as unknown);
  } catch {
    return { ...DEFAULT_PREFERENCES };
  }
}

export function savePreferences(
  preferences: Preferences,
  storage: StorageLike | null = browserStorage(),
): void {
  if (!storage) return;
  storage.setItem(PREFERENCES_KEY, JSON.stringify(preferences));
}
