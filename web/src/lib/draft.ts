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
}

export const DURATIONS = [30, 45, 60, 90, 120, 150, 180, 240, 300, 360, 480] as const;
export const MAX_MARGIN = 240;
export const MAX_BUILDINGS = 12;

/** Start now, rounded up to the next five minutes and kept inside today. */
export function defaultStart(now: Date, minutes: number, timeZone?: string): string {
  const rounded = Math.ceil(clockMinutes(now, timeZone) / 5) * 5;
  return formatClock(Math.max(0, Math.min(24 * 60 - minutes, rounded)));
}

export function draftFromPreferences(
  preferences: Preferences,
  now: Date,
  timeZone?: string,
): CampusDraft {
  return {
    campuses: [...preferences.campuses],
    buildings: [...preferences.buildings],
    start: defaultStart(now, preferences.durationMinutes, timeZone),
    minutes: preferences.durationMinutes,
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
    durationMinutes: draft.minutes,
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
    limit: 40,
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
  if (!Number.isInteger(draft.minutes) || draft.minutes < 15 || draft.minutes > 480) {
    return "时长需要在 15 和 480 分钟之间。";
  }
  if (start + draft.minutes > 24 * 60) return "时间窗不能跨越午夜。";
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
  return formatClock(Math.min(24 * 60, start + draft.minutes));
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
