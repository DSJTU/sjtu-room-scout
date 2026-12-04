import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import type { CampusAvailability, CampusRoomMatch } from "../types";
import { CampusResults, CampusResultsSkeleton } from "./CampusResults";

const room: CampusRoomMatch = {
  id: 450,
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
  study: true,
  seats: 62,
  studySeats: 31,
  roomType: "多媒体教室",
};

function availability(overrides: Partial<CampusAvailability> = {}): CampusAvailability {
  return {
    date: "2026-12-04",
    week: 12,
    fetchedAt: "2026-12-04T16:07:00+08:00",
    window: { start: "16:00", end: "18:00" },
    rooms: [room],
    total: 1,
    truncated: false,
    buildings: [],
    warnings: [],
    error: null,
    code: null,
    ...overrides,
  };
}

function renderResults(
  data: CampusAvailability,
  {
    stale = false,
    onUseNow = vi.fn(),
  }: { stale?: boolean; onUseNow?: () => void } = {},
) {
  const props = {
    data,
    timezone: "Asia/Shanghai",
    stale,
    onRefresh: vi.fn(),
    onRetry: vi.fn(),
    onUseNow,
    onRelax: vi.fn(),
    onOpenBoard: vi.fn(),
  };
  render(<CampusResults {...props} />);
  return props;
}

describe("CampusResults", () => {
  it("announces the initial loading skeleton", () => {
    render(<CampusResultsSkeleton />);
    expect(screen.getByRole("status")).toHaveAttribute("aria-busy", "true");
    expect(screen.getByText("正在读取教室占用…")).toBeInTheDocument();
  });

  it("groups rooms and opens the building board", () => {
    const props = renderResults(availability());

    expect(screen.getByRole("heading", { name: "上院" })).toBeInTheDocument();
    expect(screen.getByText("可用至 20:00")).toBeInTheDocument();
    expect(screen.getByText("之后还有 4 小时")).toBeInTheDocument();
    expect(screen.getByText("20:00 有课")).toBeInTheDocument();
    expect(screen.getByText("高等数学（张三）")).toBeInTheDocument();
    expect(screen.getByText("1 间可用")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "整栋课表 →" }));
    expect(props.onOpenBoard).toHaveBeenCalledWith(126);
  });

  it("offers safe adjustments for an empty window", () => {
    const props = renderResults(availability({ rooms: [], total: 0 }));

    expect(screen.getByText("这个时间窗没有符合条件的教室。")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "关闭结束后有课" }));
    expect(props.onRelax).toHaveBeenCalledWith({ requireClassAfter: false });
    fireEvent.click(screen.getByRole("button", { name: "清除余量限制" }));
    expect(props.onRelax).toHaveBeenCalledWith({ minFreeAfter: 0 });
  });

  it("offers a current search for an expired window", () => {
    const props = renderResults(availability(), { stale: true });

    expect(screen.getByText("这个查询时间窗已经结束。")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "按现在重新查找" }));
    expect(props.onUseNow).toHaveBeenCalled();
  });

  it("keeps a source failure distinct from an empty result", () => {
    const props = renderResults(
      availability({ rooms: [], total: 0, error: "HTTPError", code: "source_unavailable" }),
    );

    expect(screen.getByText("校方数据暂时不可用。")).toBeInTheDocument();
    expect(screen.queryByText("这个时间窗没有符合条件的教室。")).not.toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "重试" }));
    expect(props.onRetry).toHaveBeenCalled();
  });
});
