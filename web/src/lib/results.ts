import { clockMinutes, minutesOfClock } from "./section-clock";
import type { CampusAvailability, CampusRoomMatch, CampusWindow } from "../types";

export interface ResultGroup {
  key: string;
  campusName: string;
  buildingId: number;
  buildingName: string;
  rooms: CampusRoomMatch[];
}

export function durationLabel(minutes: number): string {
  const hours = Math.floor(minutes / 60);
  const rest = minutes % 60;
  if (hours && rest) return `${hours} 小时 ${rest} 分`;
  if (hours) return `${hours} 小时`;
  return `${rest} 分`;
}

/** Keep the server's recommended order, but make each building scannable. */
export function groupRooms(rooms: CampusRoomMatch[]): ResultGroup[] {
  const groups = new Map<string, ResultGroup>();
  for (const room of rooms) {
    const key = `${room.campusName}-${room.buildingId}`;
    const group = groups.get(key);
    if (group) {
      group.rooms.push(room);
    } else {
      groups.set(key, {
        key,
        campusName: room.campusName,
        buildingId: room.buildingId,
        buildingName: room.buildingName,
        rooms: [room],
      });
    }
  }
  return [...groups.values()];
}

export function nextArrangement(room: CampusRoomMatch): {
  label: string;
  detail: string | null;
} {
  return {
    label: room.nextLabel,
    detail: room.nextKind === "class" ? room.nextCourse : null,
  };
}

export function roomMeta(room: CampusRoomMatch): string {
  return `${room.floor} · ${room.seats === null ? "座位未知" : `${room.seats} 座`}`;
}

/** `freeMinutes` is the extra time after the requested window, not its length. */
export function freeAfterLabel(room: CampusRoomMatch): string {
  return room.freeMinutes > 0
    ? `之后还有 ${durationLabel(room.freeMinutes)}`
    : "覆盖整个时间窗";
}

export function occupancyLabel(room: CampusRoomMatch): string {
  return room.occupancy === null ? "人数未知" : `${room.occupancy} 人`;
}

export function resultCountLabel(
  data: Pick<CampusAvailability, "total" | "rooms">,
): string {
  return data.total > data.rooms.length
    ? `共 ${data.total} 间，显示前 ${data.rooms.length} 间`
    : `${data.total} 间可用`;
}

export function isWindowStale(
  window: CampusWindow,
  now: Date,
  timeZone?: string,
): boolean {
  const end = minutesOfClock(window.end);
  return end !== null && clockMinutes(now, timeZone) >= end;
}

export const RESULT_SORT_LABEL = "自习室优先 · 人数少 · 空闲久";
