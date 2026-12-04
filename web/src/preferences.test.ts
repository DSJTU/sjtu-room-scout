import { describe, expect, it } from "vitest";
import {
  DEFAULT_PREFERENCES,
  PREFERENCES_KEY,
  loadPreferences,
  readPreferences,
  savePreferences,
} from "./preferences";

interface FakeStorage {
  values: Map<string, string>;
  getItem(key: string): string | null;
  setItem(key: string, value: string): void;
}

function storage(initial: Record<string, string> = {}): FakeStorage {
  const values = new Map(Object.entries(initial));
  return {
    values,
    getItem: (key) => values.get(key) ?? null,
    setItem: (key, value) => {
      values.set(key, value);
    },
  };
}

describe("browser preferences", () => {
  it("falls back to defaults for missing or malformed data", () => {
    expect(readPreferences(null)).toEqual(DEFAULT_PREFERENCES);
    expect(readPreferences("nope")).toEqual(DEFAULT_PREFERENCES);
    expect(readPreferences({})).toEqual(DEFAULT_PREFERENCES);
    const broken = readPreferences({
      campuses: ["3"],
      buildings: [126, "x"],
      durationMinutes: 5,
      requireClassAfter: "yes",
      minFreeAfterMinutes: 999,
      maxOccupancy: -1,
      roomKind: "lab",
      minSeats: "x",
    });
    expect(broken).toEqual(DEFAULT_PREFERENCES);
  });

  it("keeps the valid fields and repairs only the bad ones", () => {
    const preferences = readPreferences({
      campuses: [3, 662],
      buildings: [126],
      durationMinutes: 90,
      requireClassAfter: false,
      minFreeAfterMinutes: 0,
      maxOccupancy: 10,
      roomKind: "study",
      minSeats: 100,
    });
    expect(preferences).toMatchObject({
      campuses: [3, 662],
      buildings: [126],
      durationMinutes: 90,
      requireClassAfter: false,
      minFreeAfterMinutes: 0,
      maxOccupancy: 10,
      roomKind: "study",
      minSeats: 100,
    });
    const partial = readPreferences({ durationMinutes: 200, roomKind: "plain" });
    expect(partial.durationMinutes).toBe(200);
    expect(partial.roomKind).toBe("plain");
    expect(partial.minFreeAfterMinutes).toBe(20);
  });

  it("loads, saves, and survives broken JSON", () => {
    const fake = storage();
    expect(loadPreferences(fake)).toEqual(DEFAULT_PREFERENCES);
    savePreferences(
      { ...DEFAULT_PREFERENCES, campuses: [3], durationMinutes: 90, maxOccupancy: 10 },
      fake,
    );
    const stored = fake.values.get(PREFERENCES_KEY);
    expect(stored).toBeTruthy();
    expect(loadPreferences(fake)).toMatchObject({
      campuses: [3],
      durationMinutes: 90,
      maxOccupancy: 10,
    });
    fake.values.set(PREFERENCES_KEY, "{broken");
    expect(loadPreferences(fake)).toEqual(DEFAULT_PREFERENCES);
    expect(loadPreferences(null)).toEqual(DEFAULT_PREFERENCES);
  });
});
