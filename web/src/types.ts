export type RoomKind = "any" | "study" | "plain";
export type RoomState = "class" | "closed" | "free";
export type CourseSource = "course" | "graduate" | "borrowed";
export type NextKind = "class" | "closed" | "end";

export interface SectionSlot {
  index: number;
  start: string;
  end: string;
}

export interface ClockData {
  date: string;
  week: number | null;
  timezone: string;
  now: string;
  sections: SectionSlot[];
  error?: string | null;
}

export interface CampusBuildingRef {
  id: number;
  name: string;
  campusId: number;
  campusName: string;
}

export interface CampusArea {
  id: number;
  name: string;
  buildings: CampusBuildingRef[];
}

export interface CampusDirectory {
  campuses: CampusArea[];
  error?: string | null;
}

export interface CampusWindow {
  start: string;
  end: string;
}

export interface CampusRoomMatch {
  id: number;
  name: string;
  roomCode: string;
  buildingId: number;
  buildingName: string;
  campusName: string;
  floor: string;
  occupancy: number | null;
  windowStart: string;
  windowEnd: string;
  freeUntil: string;
  freeMinutes: number;
  nextKind: NextKind;
  nextLabel: string;
  nextCourse?: string | null;
  study: boolean;
  seats: number | null;
  studySeats: number | null;
  roomType: string | null;
}

export interface CampusBuildingStatus {
  id: number;
  name: string;
  campusId: number;
  campusName: string;
  roomCount: number;
  courseData: boolean;
  occupancyData: boolean;
  occupancyKnown: number;
  capacityKnown: number;
  fetchedAt?: string | null;
  sourceDate?: string | null;
  capacityFetchedAt?: string | null;
  error?: string | null;
}

export interface CampusAvailability {
  date: string;
  week: number | null;
  fetchedAt: string;
  window: CampusWindow;
  rooms: CampusRoomMatch[];
  total: number;
  truncated: boolean;
  buildings: CampusBuildingStatus[];
  warnings: string[];
  error?: string | null;
}

export interface CampusCourseItem {
  name: string;
  teacher?: string | null;
  source: CourseSource;
  start: number;
  end: number;
  weeks: string;
}

export interface CampusRoomRow {
  id: number;
  name: string;
  roomCode: string;
  floor: string;
  occupancy?: number | null;
  study: boolean;
  seats: number | null;
  studySeats: number | null;
  roomType: string | null;
  closed: number[];
  states: RoomState[];
  courses: CampusCourseItem[];
}

export interface CampusBoard extends CampusBuildingStatus {
  week: number | null;
  sections: SectionSlot[];
  rooms: CampusRoomRow[];
  error?: string | null;
}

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
