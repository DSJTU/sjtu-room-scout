import type { RoomKind } from "./contract";

export type * from "./contract";

export interface AvailabilityRequest {
  campuses: number[];
  buildings: number[];
  start: string;
  minutes: number;
  requireClassAfter: boolean;
  minFreeAfter: number;
  maxOccupancy: number | null;
  roomKind: RoomKind;
  minSeats: number | null;
  limit?: number;
}
