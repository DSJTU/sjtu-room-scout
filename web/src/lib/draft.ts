/** One editable room search. Forms keep this local; only the query is server state. */

import type { Preferences } from "../preferences";
import type { AvailabilityRequest, CampusArea } from "../types";
import { clockMinutes, formatClock, minutesOfClock } from "./section-clock";

export interface CampusDraft {
  campuses: number[];
  buildings: number[];
  start: string;
  minutes: number;
  requireClassAfter: boolean;
  minFreeAfter: number;
  maxOccupancy: number | null;
  roomKind: "any" | "study" | "plain";
  minSeats: number | null;
  /** The saved preference, which may be longer than the remaining day. */
  preferredMinutes?: number;
}

export const DURATIONS = [15, 30, 45, 60, 90, 120, 150, 180, 240, 300, 360, 480] as const;
export const MAX_MARGIN = 240;
export const MAX_BUILDINGS = 12;
export const MIN_DURATION = 15;
export const MAX_DURATION = 480;
export const DAY_START = 8 * 60;
export const DAY_END = 22 * 60;
export const RESULT_LIMIT = 200;

export interface DefaultWindow {
  start: string;
  minutes: number;
  ended: boolean;
}

/**
 * Start now, rounded up to the next five minutes, and shorten the window so it
 * never runs past the published 22:00 section end. The preferred duration is a
 * saved default, not a promise that the whole day is still available.
 */
export function defaultWindow(
  now: Date,
  preferredMinutes: number,
  timeZone?: string,
): DefaultWindow {
  const rounded = Math.ceil(clockMinutes(now, timeZone) / 5) * 5;
  const start = Math.max(DAY_START, rounded);
  const remaining = DAY_END - start;
  if (remaining < MIN_DURATION) {
    return { start: formatClock(DAY_END), minutes: MIN_DURATION, ended: true };
  }
  const preferred = Math.max(
    MIN_DURATION,
    Math.min(MAX_DURATION, Math.round(preferredMinutes)),
  );
  const allowed = DURATIONS.filter((minutes) => minutes <= remaining);
  const minutes =
    allowed.filter((candidate) => candidate <= preferred).at(-1) ?? allowed[0] ?? MIN_DURATION;
  return { start: formatClock(start), minutes, ended: false };
}

/** Start now, rounded up, kept inside today's published section window. */
export function defaultStart(now: Date, minutes: number, timeZone?: string): string {
  return defaultWindow(now, minutes, timeZone).start;
}

export function isDayEnded(now: Date, timeZone?: string): boolean {
  return DAY_END - clockMinutes(now, timeZone) < MIN_DURATION;
}

export function availableDurations(start: string): number[] {
  const minutes = minutesOfClock(start);
  if (minutes === null) return [...DURATIONS];
  return DURATIONS.filter((candidate) => minutes + candidate <= DAY_END);
}

/** Keep a selected duration valid after the start time changes. */
export function fitDuration(start: string, minutes: number): number {
  const options = availableDurations(start);
  if (options.includes(minutes)) return minutes;
  return options.at(-1) ?? MIN_DURATION;
}

export function draftFromPreferences(
  preferences: Preferences,
  now: Date,
  timeZone?: string,
): CampusDraft {
  const window = defaultWindow(now, preferences.durationMinutes, timeZone);
  return {
    campuses: [...preferences.campuses],
    buildings: [...preferences.buildings],
    start: window.start,
    minutes: window.minutes,
    preferredMinutes: preferences.durationMinutes,
    requireClassAfter: preferences.requireClassAfter,
    minFreeAfter: preferences.minFreeAfterMinutes,
    maxOccupancy: preferences.maxOccupancy,
    roomKind: preferences.roomKind,
    minSeats: preferences.minSeats,
  };
}

export function preferencesFromDraft(draft: CampusDraft): Preferences {
  return {
    campuses: [...draft.campuses],
    buildings: [...draft.buildings],
    durationMinutes: draft.preferredMinutes ?? draft.minutes,
    requireClassAfter: draft.requireClassAfter,
    minFreeAfterMinutes: draft.minFreeAfter,
    maxOccupancy: draft.maxOccupancy,
    roomKind: draft.roomKind,
    minSeats: draft.minSeats,
  };
}

export function availabilityRequest(draft: CampusDraft): AvailabilityRequest {
  return {
    campuses: [...draft.campuses],
    buildings: [...draft.buildings],
    start: draft.start,
    minutes: draft.minutes,
    requireClassAfter: draft.requireClassAfter,
    minFreeAfter: draft.minFreeAfter,
    maxOccupancy: draft.maxOccupancy,
    roomKind: draft.roomKind,
    minSeats: draft.minSeats,
    limit: RESULT_LIMIT,
  };
}

export function toggleValue(values: number[], value: number): number[] {
  return values.includes(value)
    ? values.filter((item) => item !== value)
    : [...values, value].sort((left, right) => left - right);
}

function withCampuses(draft: CampusDraft, campuses: number[], areas: CampusArea[]): CampusDraft {
  const allIds = areas.map((area) => area.id);
  if (allIds.length === 0) return { ...draft, campuses: [] };
  const normalized =
    campuses.length === 0 || campuses.length === allIds.length
      ? []
      : [...campuses].sort((left, right) => left - right);
  const scope = new Set(normalized.length ? normalized : allIds);
  const inScope = new Set(
    areas
      .filter((area) => scope.has(area.id))
      .flatMap((area) => area.buildings.map((building) => building.id)),
  );
  return {
    ...draft,
    campuses: normalized,
    buildings: draft.buildings.filter((id) => inScope.has(id)),
  };
}

/** An empty campus list means all campuses. Clicking one from “all” narrows to it. */
export function toggleCampus(
  draft: CampusDraft,
  campusId: number,
  areas: CampusArea[],
): CampusDraft {
  if (draft.campuses.length === 0) return withCampuses(draft, [campusId], areas);
  const next = draft.campuses.includes(campusId)
    ? draft.campuses.filter((id) => id !== campusId)
    : [...draft.campuses, campusId];
  return withCampuses(draft, next, areas);
}

export function selectAllCampuses(draft: CampusDraft, areas: CampusArea[]): CampusDraft {
  return withCampuses(draft, [], areas);
}

export function draftProblem(draft: CampusDraft): string | null {
  const start = minutesOfClock(draft.start);
  if (start === null) return "开始时间需要 HH:mm。";
  if (!Number.isInteger(draft.minutes) || draft.minutes < MIN_DURATION || draft.minutes > 480) {
    return "时长需要在 15 和 480 分钟之间。";
  }
  if (start < DAY_START || start + draft.minutes > DAY_END) {
    return "查询窗口需要在 08:00 和 22:00 之间。";
  }
  if (
    !Number.isInteger(draft.minFreeAfter) ||
    draft.minFreeAfter < 0 ||
    draft.minFreeAfter > MAX_MARGIN
  ) {
    return `余量需要在 0 和 ${MAX_MARGIN} 分钟之间。`;
  }
  if (
    draft.maxOccupancy !== null &&
    (!Number.isInteger(draft.maxOccupancy) ||
      draft.maxOccupancy < 0 ||
      draft.maxOccupancy > 500)
  ) {
    return "人数上限需要在 0 和 500 之间。";
  }
  if (
    draft.minSeats !== null &&
    (!Number.isInteger(draft.minSeats) || draft.minSeats < 0 || draft.minSeats > 1000)
  ) {
    return "座位数需要在 0 和 1000 之间。";
  }
  if (draft.buildings.length > MAX_BUILDINGS) {
    return `一次最多查询 ${MAX_BUILDINGS} 栋楼。`;
  }
  return null;
}

export function endClock(draft: CampusDraft): string {
  const start = minutesOfClock(draft.start);
  if (start === null) return "";
  return formatClock(Math.min(DAY_END, start + draft.minutes));
}

export function sameQuery(left: CampusDraft, right: CampusDraft): boolean {
  return (
    left.start === right.start &&
    left.minutes === right.minutes &&
    left.requireClassAfter === right.requireClassAfter &&
    left.minFreeAfter === right.minFreeAfter &&
    left.maxOccupancy === right.maxOccupancy &&
    left.roomKind === right.roomKind &&
    left.minSeats === right.minSeats &&
    left.campuses.join(",") === right.campuses.join(",") &&
    left.buildings.join(",") === right.buildings.join(",")
  );
}
