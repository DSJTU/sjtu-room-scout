import { describe, expect, it } from "vitest";
import {
  campusDateLabel,
  clockMinutes,
  clockOfTimestamp,
  currentSection,
  formatClock,
  minutesOfClock,
  sectionLabel,
  sectionMoment,
  type SectionSlot,
} from "./section-clock";

const sections: SectionSlot[] = [
  { index: 1, start: "08:00", end: "08:45" },
  { index: 2, start: "08:55", end: "09:40" },
  { index: 3, start: "10:00", end: "10:45" },
  { index: 4, start: "10:55", end: "11:40" },
  { index: 5, start: "12:00", end: "12:45" },
  { index: 6, start: "12:55", end: "13:40" },
  { index: 7, start: "14:00", end: "14:45" },
  { index: 8, start: "14:55", end: "15:40" },
  { index: 9, start: "16:00", end: "16:45" },
  { index: 10, start: "16:55", end: "17:40" },
  { index: 11, start: "18:00", end: "18:45" },
  { index: 12, start: "18:55", end: "19:40" },
  { index: 13, start: "20:00", end: "20:20" },
  { index: 14, start: "21:15", end: "22:00" },
];

describe("section clock", () => {
  it("parses and formats clock strings", () => {
    expect(minutesOfClock("8:00")).toBe(480);
    expect(minutesOfClock(" 08:00 ")).toBe(480);
    expect(minutesOfClock("22:00")).toBe(1320);
    expect(minutesOfClock("24:00")).toBeNull();
    expect(minutesOfClock("0800")).toBeNull();
    expect(formatClock(8 * 60 + 5)).toBe("08:05");
  });

  it("locates a minute in the section table and keeps breaks separate", () => {
    const at = (clock: string) => sectionMoment(sections, minutesOfClock(clock)!);
    expect(at("07:59")).toMatchObject({ kind: "before", upcoming: { index: 1 } });
    expect(at("08:00")).toMatchObject({ kind: "class", current: { index: 1 } });
    expect(at("08:44")).toMatchObject({ kind: "class", current: { index: 1 } });
    expect(at("08:45")).toMatchObject({
      kind: "break",
      previous: { index: 1 },
      upcoming: { index: 2 },
    });
    expect(at("12:50")).toMatchObject({ kind: "break", previous: { index: 5 } });
    expect(at("20:10")).toMatchObject({ kind: "class", current: { index: 13 } });
    expect(at("20:30")).toMatchObject({ kind: "break", previous: { index: 13 } });
    expect(at("21:15")).toMatchObject({ kind: "class", current: { index: 14 } });
    expect(at("22:00")).toEqual({ kind: "after" });
    expect(sectionMoment([], 600)).toBeNull();
  });

  it("returns a section only while a class is in progress", () => {
    expect(currentSection(sections, minutesOfClock("21:20")!)?.index).toBe(14);
    expect(currentSection(sections, minutesOfClock("20:30")!)).toBeNull();
    expect(currentSection(sections, minutesOfClock("22:00")!)).toBeNull();
  });

  it("labels the current moment for the masthead", () => {
    expect(sectionLabel(sectionMoment(sections, 8 * 60)!)).toBe("第 1 节 08:00–08:45");
    expect(sectionLabel(sectionMoment(sections, 8 * 60 + 50)!)).toBe(
      "课间 · 第 2 节 08:55 开始",
    );
    expect(sectionLabel(sectionMoment(sections, 7 * 60)!)).toBe("第 1 节 08:00 开始");
    expect(sectionLabel(sectionMoment(sections, 23 * 60)!)).toBe("今日节次已结束");
  });

  it("reads the clock in the campus timezone", () => {
    expect(clockMinutes(new Date("2026-12-04T05:30:00Z"), "Asia/Shanghai")).toBe(13 * 60 + 30);
    expect(clockMinutes(new Date(2026, 11, 4, 13, 30))).toBe(13 * 60 + 30);
    expect(clockOfTimestamp("2026-12-04T08:07:00Z", "Asia/Shanghai")).toBe("16:07");
    expect(clockOfTimestamp(null)).toBe("—");
    expect(clockOfTimestamp("not a timestamp")).toBe("—");
  });

  it("formats the campus date and weekday", () => {
    expect(campusDateLabel("2026-12-04", "Asia/Shanghai")).toBe("12月4日 · 周五");
    expect(campusDateLabel("not-a-date", "Asia/Shanghai")).toBe("");
    expect(campusDateLabel(null)).toBe("");
  });
});
