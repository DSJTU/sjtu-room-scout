import { describe, expect, it } from "vitest";
import type { CampusArea } from "../types";
import type { Preferences } from "../preferences";
import { DEFAULT_PREFERENCES } from "../preferences";
import {
  availabilityRequest,
  defaultStart,
  draftFromPreferences,
  draftProblem,
  endClock,
  selectAllCampuses,
  sameQuery,
  toggleCampus,
  toggleValue,
  type CampusDraft,
} from "./draft";

const areas: CampusArea[] = [
  {
    id: 3,
    name: "闵行校区",
    buildings: [
      { id: 126, name: "上院", campusId: 3, campusName: "闵行校区" },
      { id: 127, name: "下院", campusId: 3, campusName: "闵行校区" },
    ],
  },
  {
    id: 662,
    name: "徐汇校区",
    buildings: [{ id: 663, name: "新上院", campusId: 662, campusName: "徐汇校区" }],
  },
];

const preferences: Preferences = {
  ...DEFAULT_PREFERENCES,
  campuses: [],
  buildings: [],
};

const draft = draftFromPreferences(
  preferences,
  new Date("2026-12-04T13:07:00+08:00"),
  "Asia/Shanghai",
);

describe("campus draft", () => {
  it("starts now, rounded up, and never runs past midnight", () => {
    expect(defaultStart(new Date("2026-12-04T13:07:00+08:00"), 120)).toBe("13:10");
    expect(defaultStart(new Date("2026-12-04T13:10:00+08:00"), 120)).toBe("13:10");
    expect(defaultStart(new Date("2026-12-04T23:30:00+08:00"), 120)).toBe("22:00");
    expect(defaultStart(new Date("2026-12-04T23:30:00+08:00"), 480)).toBe("16:00");
    expect(defaultStart(new Date("2026-12-04T05:30:00Z"), 120, "Asia/Shanghai")).toBe("13:30");
  });

  it("derives the query from saved preferences", () => {
    expect(draft).toMatchObject({
      campuses: [],
      buildings: [],
      minutes: 120,
      requireClassAfter: true,
      minFreeAfter: 20,
      maxOccupancy: null,
      roomKind: "any",
      minSeats: null,
      start: "13:10",
    });
    expect(endClock(draft)).toBe("15:10");
  });

  it("treats an empty campus list as all campuses and narrows on a click", () => {
    const narrowed = toggleCampus({ ...draft, buildings: [126, 663] }, 3, areas);
    expect(narrowed.campuses).toEqual([3]);
    expect(narrowed.buildings).toEqual([126]);
    expect(toggleCampus(narrowed, 3, areas).campuses).toEqual([]);
    expect(selectAllCampuses(narrowed, areas).campuses).toEqual([]);
    expect(toggleValue([1, 3], 2)).toEqual([1, 2, 3]);
    expect(toggleValue([1, 2], 2)).toEqual([1]);
  });

  it("normalizes a selection that covers every campus back to ‘all’", () => {
    const onlyMinhang: CampusDraft = { ...draft, campuses: [3], buildings: [126] };
    const both = toggleCampus(onlyMinhang, 662, areas);
    expect(both.campuses).toEqual([]);
    expect(both.buildings).toEqual([126]);
  });

  it("rejects unusable windows before a request is made", () => {
    expect(draftProblem(draft)).toBeNull();
    expect(draftProblem({ ...draft, start: "25:00" })).toMatch(/HH:mm/);
    expect(draftProblem({ ...draft, start: "23:00" })).toMatch(/午夜/);
    expect(draftProblem({ ...draft, minFreeAfter: 300 })).toMatch(/余量/);
    expect(draftProblem({ ...draft, maxOccupancy: -1 })).toMatch(/人数/);
    expect(draftProblem({ ...draft, maxOccupancy: 501 })).toMatch(/人数/);
    expect(draftProblem({ ...draft, minSeats: -5 })).toMatch(/座位/);
    expect(draftProblem({ ...draft, minSeats: 1001 })).toMatch(/座位/);
    expect(draftProblem({ ...draft, minutes: 10 })).toMatch(/时长/);
    expect(
      draftProblem({
        ...draft,
        buildings: Array.from({ length: 13 }, (_, index) => index + 1),
      }),
    ).toMatch(/最多/);
  });

  it("compares the applied query without caring about reference identity", () => {
    expect(sameQuery(draft, { ...draft, buildings: [...draft.buildings] })).toBe(true);
    expect(sameQuery(draft, { ...draft, minutes: 60 })).toBe(false);
    expect(sameQuery(draft, { ...draft, campuses: [3] })).toBe(false);
  });

  it("turns the draft into the server request without sharing arrays", () => {
    const request = availabilityRequest({ ...draft, buildings: [126] });
    expect(request).toMatchObject({
      campuses: [],
      buildings: [126],
      start: "13:10",
      minutes: 120,
      requireClassAfter: true,
      minFreeAfter: 20,
      roomKind: "any",
      limit: 40,
    });
    request.buildings.push(127);
    expect(draft.buildings).toEqual([]);
  });
});
