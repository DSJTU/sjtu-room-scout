import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { App } from "./App";
import { fetchAvailability, fetchBoard, fetchClock, fetchDirectory } from "./api";
import { PREFERENCES_KEY } from "./preferences";
import type {
  CampusAvailability,
  CampusBoard,
  CampusDirectory,
  ClockData,
  SectionSlot,
} from "./types";

vi.mock("./api", () => ({
  fetchAvailability: vi.fn(),
  fetchBoard: vi.fn(),
  fetchClock: vi.fn(),
  fetchDirectory: vi.fn(),
}));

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

const clock: ClockData = {
  date: "2026-12-04",
  week: 12,
  timezone: "Asia/Shanghai",
  now: "2026-12-04T16:00:00+08:00",
  sections,
  error: null,
  code: null,
};

const directory: CampusDirectory = {
  error: null,
  code: null,
  campuses: [
    {
      id: 3,
      name: "闵行校区",
      buildings: [
        { id: 126, name: "上院", campusId: 3, campusName: "闵行校区" },
        { id: 128, name: "中院", campusId: 3, campusName: "闵行校区" },
      ],
    },
    {
      id: 662,
      name: "徐汇校区",
      buildings: [{ id: 663, name: "新上院", campusId: 662, campusName: "徐汇校区" }],
    },
  ],
};

const availability: CampusAvailability = {
  date: "2026-12-04",
  week: 12,
  fetchedAt: "2026-12-04T16:07:00+08:00",
  window: { start: "16:00", end: "18:00" },
  rooms: [
    {
      id: 450,
      name: "上院100",
      roomCode: "SY100",
      buildingId: 126,
      buildingName: "上院",
      campusName: "闵行校区",
      floor: "上院一层",
      occupancy: 4,
      windowStart: "16:00",
      windowEnd: "18:00",
      freeUntil: "20:00",
      freeMinutes: 120,
      nextKind: "class",
      nextLabel: "20:00 有课",
      nextCourse: "高等数学（张三）",
      study: true,
      seats: 62,
      studySeats: 31,
      roomType: "多媒体教室",
    },
  ],
  total: 1,
  truncated: false,
  buildings: [
    {
      id: 126,
      name: "上院",
      campusId: 3,
      campusName: "闵行校区",
      roomCount: 58,
      courseData: true,
      occupancyData: true,
      occupancyKnown: 46,
      capacityKnown: 46,
      fetchedAt: "2026-12-04T16:07:00+08:00",
      sourceDate: "2026-12-04",
      capacityFetchedAt: "2026-12-04T16:07:00+08:00",
      error: null,
      code: null,
    },
    {
      id: 128,
      name: "中院",
      campusId: 3,
      campusName: "闵行校区",
      roomCount: 48,
      courseData: false,
      occupancyData: false,
      occupancyKnown: 0,
      capacityKnown: 0,
      fetchedAt: "2026-12-04T16:07:00+08:00",
      sourceDate: "2026-12-04",
      capacityFetchedAt: null,
      error: null,
      code: null,
    },
  ],
  warnings: [],
  error: null,
  code: null,
};

const board: CampusBoard = {
  id: 126,
  name: "上院",
  campusId: 3,
  campusName: "闵行校区",
  roomCount: 1,
  courseData: true,
  occupancyData: true,
  occupancyKnown: 1,
  capacityKnown: 1,
  fetchedAt: "2026-12-04T16:07:00+08:00",
  sourceDate: "2026-12-04",
  capacityFetchedAt: "2026-12-04T16:07:00+08:00",
  week: 12,
  sections,
  rooms: [
    {
      id: 450,
      name: "上院100",
      roomCode: "SY100",
      floor: "上院一层",
      occupancy: 4,
      study: true,
      seats: 62,
      studySeats: 31,
      roomType: "多媒体教室",
      closed: [13, 14],
      states: ["class", ...Array.from({ length: 12 }, () => "free" as const), "closed"],
      courses: [
        {
          name: "高等数学",
          teacher: "张三",
          source: "course",
          start: 1,
          end: 1,
          weeks: "1–16",
        },
      ],
    },
  ],
  error: null,
  code: null,
};

function renderPage() {
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false, gcTime: 0 }, mutations: { retry: false } },
  });
  return render(
    <QueryClientProvider client={client}>
      <App />
    </QueryClientProvider>,
  );
}

function mockHappyPath() {
  vi.mocked(fetchClock).mockResolvedValue(clock);
  vi.mocked(fetchDirectory).mockResolvedValue(directory);
  vi.mocked(fetchAvailability).mockResolvedValue(availability);
  vi.mocked(fetchBoard).mockResolvedValue(board);
}

beforeEach(() => {
  vi.setSystemTime(new Date("2026-12-04T16:00:00+08:00"));
});

afterEach(() => {
  vi.useRealTimers();
  vi.resetAllMocks();
});

it("searches with the browser defaults and lists qualifying rooms", async () => {
  mockHappyPath();
  renderPage();

  expect(await screen.findByText("上院100")).toBeInTheDocument();
  expect(screen.getByText("1 间可用")).toBeInTheDocument();
  expect(screen.getByText(/高等数学（张三）/)).toBeInTheDocument();
  expect(screen.getByText("自习室")).toBeInTheDocument();
  expect(screen.getByText(/中院 没有校方课表数据/)).toBeInTheDocument();
  const query = vi.mocked(fetchAvailability).mock.calls[0]![0];
  expect(query).toMatchObject({
    campuses: [],
    buildings: [],
    minutes: 120,
    requireClassAfter: true,
    minFreeAfter: 20,
    maxOccupancy: null,
    roomKind: "any",
    minSeats: null,
    limit: 200,
  });
  expect(query.start).toBe("16:00");
});

it("sends the room kind chosen in the filter form", async () => {
  mockHappyPath();
  renderPage();

  await screen.findByText("上院100");
  fireEvent.change(screen.getByLabelText("教室类型"), { target: { value: "study" } });
  fireEvent.click(screen.getByRole("button", { name: /^查找/ }));
  await waitFor(() =>
    expect(vi.mocked(fetchAvailability).mock.calls.at(-1)![0]).toMatchObject({
      roomKind: "study",
    }),
  );
});

it("sends the minimum seat count chosen in the filter form", async () => {
  mockHappyPath();
  renderPage();

  await screen.findByText("上院100");
  expect(screen.getByText(/上院一层 · 62 座/)).toBeInTheDocument();
  fireEvent.change(screen.getByLabelText("座位数不少于"), { target: { value: "100" } });
  fireEvent.click(screen.getByRole("button", { name: /^查找/ }));
  await waitFor(() =>
    expect(vi.mocked(fetchAvailability).mock.calls.at(-1)![0]).toMatchObject({
      minSeats: 100,
    }),
  );
});

it("keeps a source failure distinct from an empty result", async () => {
  mockHappyPath();
  vi.mocked(fetchAvailability).mockResolvedValue({
    ...availability,
    rooms: [],
    total: 0,
    error: "HTTPError",
  });
  renderPage();

  expect(await screen.findByText(/这不代表没有空教室/)).toBeInTheDocument();
  expect(screen.queryByText(/这个时间窗没有符合条件的教室/)).not.toBeInTheDocument();
});

it("saves the last applied search as the browser default", async () => {
  mockHappyPath();
  renderPage();

  await screen.findByText("上院100");
  fireEvent.change(screen.getByLabelText("时长"), { target: { value: "90" } });
  fireEvent.click(screen.getByRole("button", { name: /^查找/ }));
  await waitFor(() => expect(vi.mocked(fetchAvailability)).toHaveBeenCalledTimes(2));
  const stored = JSON.parse(globalThis.localStorage.getItem(PREFERENCES_KEY) ?? "null") as {
    campuses: number[];
    durationMinutes: number;
    roomKind: string;
  };
  expect(stored).toMatchObject({
    campuses: [],
    buildings: [],
    durationMinutes: 90,
    roomKind: "any",
  });
});

it("restores the default filters", async () => {
  mockHappyPath();
  renderPage();

  await screen.findByText("上院100");
  const duration = screen.getByLabelText("时长");
  fireEvent.change(duration, { target: { value: "90" } });
  expect(duration).toHaveValue("90");
  fireEvent.click(screen.getByRole("button", { name: "恢复默认" }));
  expect(screen.getByLabelText("时长")).toHaveValue("120");
});

it("shortens the default search window late in the day", async () => {
  vi.setSystemTime(new Date("2026-12-04T20:50:00+08:00"));
  mockHappyPath();
  renderPage();

  await screen.findByText("上院100");
  const query = vi.mocked(fetchAvailability).mock.calls[0]![0];
  expect(query.start).toBe("20:50");
  expect(query.minutes).toBe(60);
  expect(screen.getByRole("button", { name: "查找 20:50–21:50" })).toBeInTheDocument();
});

it("stops searching after the published day ends", async () => {
  vi.setSystemTime(new Date("2026-12-04T22:00:00+08:00"));
  mockHappyPath();
  renderPage();

  expect(await screen.findByText("今天的查询已结束。")).toBeInTheDocument();
  expect(fetchAvailability).not.toHaveBeenCalled();
});

it("keeps a board source failure actionable", async () => {
  mockHappyPath();
  vi.mocked(fetchBoard).mockResolvedValue({
    ...board,
    rooms: [],
    error: "HTTPError",
    code: "source_unavailable",
  });
  renderPage();

  await screen.findByText("上院100");
  fireEvent.click(screen.getByRole("button", { name: "完整课表" }));
  expect(await screen.findByText("校方数据暂时不可用。")).toBeInTheDocument();
  fireEvent.click(screen.getByRole("button", { name: "重试" }));
  await waitFor(() => expect(fetchBoard).toHaveBeenCalledTimes(2));
});

it("shows a stale-window notice for an expired result", async () => {
  vi.setSystemTime(new Date("2026-12-04T18:00:00+08:00"));
  mockHappyPath();
  renderPage();

  expect(await screen.findByText("这个查询时间窗已经结束。")).toBeInTheDocument();
  expect(
    screen.getByRole("button", { name: "按现在重新查找" }),
  ).toBeInTheDocument();
});

it("opens a building board from a result group", async () => {
  mockHappyPath();
  renderPage();

  await screen.findByText("上院100");
  fireEvent.click(screen.getByRole("button", { name: "整栋课表 →" }));
  expect(
    await screen.findByRole("table", { name: /每间教室当天 14 个节次/ }),
  ).toBeInTheDocument();
  await waitFor(() =>
    expect(fetchBoard).toHaveBeenCalledWith(126, false, expect.any(AbortSignal)),
  );
});

it("does not mark a section current during a break", async () => {
  vi.setSystemTime(new Date("2026-12-04T20:30:00+08:00"));
  mockHappyPath();
  renderPage();

  fireEvent.click(screen.getByRole("button", { name: "完整课表" }));
  expect(
    await screen.findByRole("table", { name: /每间教室当天 14 个节次/ }),
  ).toBeInTheDocument();
  expect(
    screen.queryByRole("columnheader", { name: /当前节次/ }),
  ).not.toBeInTheDocument();
  expect(
    screen.queryByRole("button", { name: /定位到当前节次/ }),
  ).not.toBeInTheDocument();
});

it("scrolls to the current section when requested", async () => {
  mockHappyPath();
  renderPage();

  await screen.findByText("上院100");
  fireEvent.click(screen.getByRole("button", { name: "完整课表" }));
  await screen.findByRole("table", { name: /每间教室当天 14 个节次/ });
  const scroll = vi
    .spyOn(Element.prototype, "scrollIntoView")
    .mockImplementation(() => {});
  fireEvent.click(screen.getByRole("button", { name: /定位到当前节次/ }));
  expect(scroll).toHaveBeenCalledWith(
    expect.objectContaining({ block: "nearest", inline: "center" }),
  );
  scroll.mockRestore();
});

it("shows the full matrix and course detail for one building", async () => {
  mockHappyPath();
  renderPage();

  await screen.findByText("上院100");
  fireEvent.click(screen.getByRole("button", { name: "完整课表" }));
  expect(
    await screen.findByRole("table", { name: /每间教室当天 14 个节次/ }),
  ).toBeInTheDocument();
  await waitFor(() =>
    expect(fetchBoard).toHaveBeenCalledWith(126, false, expect.any(AbortSignal)),
  );
  expect(screen.getByText(/人数 1\/1 间/)).toBeInTheDocument();
  expect(screen.getByText(/座位 1\/1 间/)).toBeInTheDocument();
  expect(screen.getByRole("columnheader", { name: "座位" })).toBeInTheDocument();
  const current = screen.getByRole("columnheader", {
    name: /第 9 节 16:00–16:45，当前节次/,
  });
  expect(current).toHaveAttribute("aria-current", "time");
  expect(current).toHaveAttribute("data-current-section", "true");
  expect(current).toHaveClass("is-now");
  expect(
    screen.getByRole("button", { name: /定位到当前节次：第 9 节/ }),
  ).toBeInTheDocument();
  expect(screen.getByRole("region", { name: /上院课表，可左右滚动/ })).toHaveAttribute(
    "tabindex",
    "0",
  );
  expect(screen.getByText("课程明细（1 条）")).toBeInTheDocument();
  fireEvent.click(screen.getByText("课程明细（1 条）"));
  expect(screen.getByText("高等数学")).toBeInTheDocument();
  expect(screen.getByText("本科")).toBeInTheDocument();
});
