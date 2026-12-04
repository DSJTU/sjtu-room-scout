import { describe, expect, it } from "vitest";
import type { CampusRoomMatch } from "../types";
import {
  durationLabel,
  freeAfterLabel,
  groupRooms,
  isWindowStale,
  nextArrangement,
  occupancyLabel,
  resultCountLabel,
  roomMeta,
} from "./results";

function room(overrides: Partial<CampusRoomMatch> = {}): CampusRoomMatch {
  return {
    id: 1,
    name: "上院100",
    roomCode: "SY100",
    buildingId: 126,
    buildingName: "上院",
    campusName: "闵行校区",
    floor: "一层",
    occupancy: 4,
    windowStart: "16:00",
    windowEnd: "18:00",
    freeUntil: "20:00",
    freeMinutes: 240,
    nextKind: "class",
    nextLabel: "20:00 有课",
    nextCourse: "高等数学（张三）",
    study: false,
    seats: 62,
    studySeats: null,
    roomType: null,
    ...overrides,
  };
}

describe("result helpers", () => {
  it("groups rooms by building while preserving the server order", () => {
    const groups = groupRooms([
      room({ id: 1 }),
      room({ id: 2, buildingId: 128, buildingName: "中院" }),
      room({ id: 3 }),
    ]);
    expect(groups.map((group) => group.buildingName)).toEqual(["上院", "中院"]);
    expect(groups[0]!.rooms.map((item) => item.id)).toEqual([1, 3]);
    expect(groups[1]!.rooms).toHaveLength(1);
  });

  it("uses the server's next label and adds the course name", () => {
    expect(nextArrangement(room())).toEqual({
      label: "20:00 有课",
      detail: "高等数学（张三）",
    });
    expect(nextArrangement(room({ nextKind: "end", nextLabel: "当日无后续安排" }))).toEqual({
      label: "当日无后续安排",
      detail: null,
    });
  });

  it("does not turn missing values into zero", () => {
    const unknown = room({ occupancy: null, seats: null });
    expect(occupancyLabel(unknown)).toBe("人数未知");
    expect(roomMeta(unknown)).toBe("一层 · 座位未知");
    expect(occupancyLabel(room())).toBe("4 人");
    expect(roomMeta(room())).toBe("一层 · 62 座");
  });

  it("detects a search window that has already ended", () => {
    const window = { start: "16:00", end: "18:00" };
    expect(
      isWindowStale(window, new Date("2026-12-04T17:59:00+08:00"), "Asia/Shanghai"),
    ).toBe(false);
    expect(
      isWindowStale(window, new Date("2026-12-04T18:00:00+08:00"), "Asia/Shanghai"),
    ).toBe(true);
    expect(isWindowStale({ start: "16:00", end: "bad" }, new Date(), "Asia/Shanghai")).toBe(
      false,
    );
  });

  it("describes durations and truncated totals clearly", () => {
    expect(durationLabel(240)).toBe("4 小时");
    expect(durationLabel(150)).toBe("2 小时 30 分");
    expect(durationLabel(45)).toBe("45 分");
    expect(freeAfterLabel(room())).toBe("之后还有 4 小时");
    expect(freeAfterLabel(room({ freeMinutes: 0 }))).toBe("覆盖整个时间窗");
    expect(resultCountLabel({ total: 2, rooms: [room(), room({ id: 2 })] })).toBe("2 间可用");
    expect(resultCountLabel({ total: 298, rooms: [room()] })).toBe("共 298 间，显示前 1 间");
  });
});
