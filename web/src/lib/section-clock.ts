/** Which campus class section a wall-clock minute belongs to. */

export interface SectionSlot {
  index: number;
  start: string;
  end: string;
}

export type SectionMoment =
  | { kind: "before"; upcoming: SectionSlot }
  | { kind: "class"; current: SectionSlot }
  | { kind: "break"; previous: SectionSlot; upcoming: SectionSlot }
  | { kind: "after" };

const CLOCK = /^([01]?\d|2[0-3]):([0-5]\d)$/;

/** Minutes since midnight for a server-provided "HH:mm" section bound. */
export function minutesOfClock(value: string): number | null {
  const match = CLOCK.exec(value.trim());
  if (!match) return null;
  const [, hour = "", minute = ""] = match;
  return Number(hour) * 60 + Number(minute);
}

export function formatClock(minutes: number): string {
  const hour = Math.floor(minutes / 60);
  const minute = minutes % 60;
  return `${String(hour).padStart(2, "0")}:${String(minute).padStart(2, "0")}`;
}

/** Minutes since midnight in the campus timezone. */
export function clockMinutes(now: Date, timeZone?: string): number {
  if (!timeZone) return now.getHours() * 60 + now.getMinutes();
  const parts = new Intl.DateTimeFormat("en-GB", {
    timeZone,
    hour: "2-digit",
    minute: "2-digit",
    hourCycle: "h23",
  }).formatToParts(now);
  const values: Record<string, string> = {};
  for (const part of parts) values[part.type] = part.value;
  return Number(values.hour) * 60 + Number(values.minute);
}

const DATE_ONLY = /^(\d{4})-(\d{2})-(\d{2})$/;

/** Format a server date (YYYY-MM-DD) as a compact campus-local label. */
export function campusDateLabel(value: string | null | undefined, timeZone?: string): string {
  const match = DATE_ONLY.exec(value ?? "");
  if (!match) return "";
  const [, year = "", month = "", day = ""] = match;
  const date = new Date(Date.UTC(Number(year), Number(month) - 1, Number(day), 4));
  const weekday = new Intl.DateTimeFormat("zh-CN", {
    timeZone,
    weekday: "short",
  }).format(date);
  return `${Number(month)}月${Number(day)}日 · ${weekday}`;
}

/** Format a server timestamp (ISO, offset-aware) as HH:mm in the campus zone. */
export function clockOfTimestamp(value: string | Date | null | undefined, timeZone?: string): string {
  if (!value) return "—";
  const date = typeof value === "string" ? new Date(value) : value;
  if (Number.isNaN(date.getTime())) return "—";
  return new Intl.DateTimeFormat("en-GB", {
    timeZone,
    hour: "2-digit",
    minute: "2-digit",
    hourCycle: "h23",
  }).format(date);
}

/**
 * Locates a minute in the published section table. A break stays a break: the
 * ten minutes between two sections must not read as the earlier section.
 */
export function sectionMoment(sections: SectionSlot[], minutes: number): SectionMoment | null {
  for (const [position, item] of sections.entries()) {
    const start = minutesOfClock(item.start);
    const end = minutesOfClock(item.end);
    if (start === null || end === null) continue;
    if (start <= minutes && minutes < end) return { kind: "class", current: item };
    if (minutes < start) {
      const previous = position > 0 ? sections[position - 1] : undefined;
      const previousEnd = previous ? minutesOfClock(previous.end) : null;
      if (previous && previousEnd !== null && previousEnd <= minutes) {
        return { kind: "break", previous, upcoming: item };
      }
      return { kind: "before", upcoming: item };
    }
  }
  const last = sections.at(-1);
  return last ? { kind: "after" } : null;
}

/** The class section containing the minute, ignoring breaks and the closed day. */
export function currentSection(
  sections: SectionSlot[],
  minutes: number,
): SectionSlot | null {
  const moment = sectionMoment(sections, minutes);
  return moment?.kind === "class" ? moment.current : null;
}

export function sectionLabel(moment: SectionMoment): string {
  switch (moment.kind) {
    case "class":
      return `第 ${moment.current.index} 节 ${moment.current.start}–${moment.current.end}`;
    case "break":
      return `课间 · 第 ${moment.upcoming.index} 节 ${moment.upcoming.start} 开始`;
    case "before":
      return `第 ${moment.upcoming.index} 节 ${moment.upcoming.start} 开始`;
    case "after":
      return "今日节次已结束";
  }
}
