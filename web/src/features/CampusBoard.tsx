import { useRef } from "react";
import { PageStatus } from "../components/PageStatus";
import { cn } from "../lib/cn";
import { friendlySourceError, type FriendlyError } from "../lib/errors";
import { clockMinutes, clockOfTimestamp, currentSection } from "../lib/section-clock";
import type { CampusBoard, CampusBuildingRef, CampusCourseItem, RoomState } from "../types";

const STATE_LABELS: Record<RoomState, string> = { class: "课", closed: "关", free: "空" };
const SOURCE_LABELS = { course: "本科", graduate: "研究生", borrowed: "借用" } as const;
const LEGEND = [
  { state: "free" as const, label: "空闲" },
  { state: "class" as const, label: "有课" },
  { state: "closed" as const, label: "未开放" },
];

function courseAt(courses: CampusCourseItem[], section: number): CampusCourseItem | undefined {
  return courses.find((item) => item.start <= section && section <= item.end);
}

export function CampusBoardView({
  data,
  now,
  buildings,
  buildingId,
  onChange,
  onRefresh,
  onRetry,
  loading,
  error,
  timezone,
}: {
  data?: CampusBoard;
  now: Date;
  buildings: CampusBuildingRef[];
  buildingId: number | null;
  onChange: (id: number) => void;
  onRefresh: () => void;
  onRetry: () => void;
  loading: boolean;
  error?: FriendlyError | null;
  timezone?: string;
}) {
  const groups = new Map<string, CampusBuildingRef[]>();
  for (const building of buildings) {
    const group = groups.get(building.campusName);
    if (group) group.push(building);
    else groups.set(building.campusName, [building]);
  }
  const courseCount = data?.rooms.reduce((total, room) => total + room.courses.length, 0) ?? 0;
  const activeSection = data?.sections.length
    ? currentSection(data.sections, clockMinutes(now, timezone))
    : null;
  const tableRef = useRef<HTMLDivElement>(null);
  const scrollToCurrent = () => {
    const container = tableRef.current;
    const header = container?.querySelector<HTMLElement>(
      '[data-current-section="true"]',
    );
    if (!container || !header) return;
    const reduced =
      typeof window !== "undefined" &&
      window.matchMedia?.("(prefers-reduced-motion: reduce)")?.matches;
    const containerRect = container.getBoundingClientRect();
    const headerRect = header.getBoundingClientRect();
    const offset =
      headerRect.left -
      containerRect.left -
      (container.clientWidth - headerRect.width) / 2;
    container.scrollTo?.(
      {
        left: Math.max(0, container.scrollLeft + offset),
        behavior: reduced ? "auto" : "smooth",
      },
    );
  };

  return (
    <div className="flex flex-col gap-3" aria-busy={loading}>
      <div className="flex flex-wrap items-end gap-2">
        <label className="min-w-[13rem] flex-1">
          <span className="field-label">教学楼</span>
          <select
            className="input"
            value={buildingId ?? ""}
            onChange={(event) => onChange(Number(event.target.value))}
          >
            {[...groups.entries()].map(([campus, items]) => (
              <optgroup key={campus} label={campus}>
                {items.map((building) => (
                  <option key={building.id} value={building.id}>
                    {building.name}
                  </option>
                ))}
              </optgroup>
            ))}
          </select>
        </label>
        <button type="button" className="btn btn-secondary" onClick={onRefresh} disabled={loading}>
          {loading ? "刷新中…" : "刷新人数/座位"}
        </button>
      </div>

      {error && (
        <PageStatus
          state="error"
          message={error.message}
          detail={error.detail}
          action={{ label: "重试", onClick: onRetry }}
        />
      )}

      {!error && loading && !data && <PageStatus state="loading" message="正在读取教室课表…" />}

      {data?.error &&
        (() => {
          const sourceError = friendlySourceError(data.code);
          return (
            <PageStatus
              state="error"
              message={sourceError.message}
              detail={sourceError.detail}
              action={{ label: "重试", onClick: onRetry }}
            />
          );
        })()}

      {data && !data.error && (
        <>
          <div className="flex flex-wrap items-baseline gap-x-3 gap-y-1 text-xs text-ink-soft">
            <span className="text-sm font-medium text-ink">{data.roomCount} 间教室</span>
            <span title="有人数数据的教室 / 教室总数">
              人数 {data.occupancyKnown}/{data.roomCount} 间
            </span>
            <span title="有座位数据的教室 / 教室总数">
              座位 {data.capacityKnown}/{data.roomCount} 间
            </span>
            <span>{data.week ? `第 ${data.week} 教学周` : "教学周未知"}</span>
            <span className="tabular-nums">{data.sourceDate ?? "日期未知"}</span>
            <span className="flex-1" />
            {data.fetchedAt && (
              <span className="tabular-nums">更新于 {clockOfTimestamp(data.fetchedAt, timezone)}</span>
            )}
          </div>

          {!data.courseData && (
            <PageStatus
              state="warning"
              message="这栋楼没有校方课表数据。"
              detail="空教室判定不可用，只能查看人数与座位。"
            />
          )}

          <div className="flex flex-wrap items-center gap-x-4 gap-y-1 text-xs text-ink-soft">
            {LEGEND.map((item) => (
              <span key={item.state} className="inline-flex items-center gap-1.5">
                <span className={`cell is-${item.state}`} aria-hidden="true" />
                {item.label}
              </span>
            ))}
            {activeSection && (
              <button
                type="button"
                className="ms-auto inline-flex min-h-10 items-center gap-1.5 rounded-full border border-accent/25 bg-accent/5 px-2.5 text-xs font-medium text-accent transition-colors hover:bg-accent/10 md:min-h-8"
                aria-label={`定位到当前节次：第 ${activeSection.index} 节 ${activeSection.start}–${activeSection.end}`}
                onClick={scrollToCurrent}
              >
                <span className="size-1.5 rounded-full bg-accent" aria-hidden="true" />
                现在 · 第 {activeSection.index} 节
              </button>
            )}
          </div>

          {data.rooms.length === 0 ? (
            <PageStatus state="empty" message="这栋楼暂时没有教室数据。" />
          ) : (
            <>
              <p id="board-scroll-hint" className="m-0 text-xs text-ink-soft md:hidden">
                左右滑动查看 14 个节次
              </p>
              <div
                ref={tableRef}
                role="region"
                tabIndex={0}
                aria-label={`${data.name}课表，可左右滚动查看 14 个节次`}
                aria-describedby="board-scroll-hint"
                className="matrix-scroll max-h-[72vh] overflow-auto rounded-xl border border-line bg-surface"
              >
                <table className="matrix">
                  <caption className="sr-only">
                    {data.name} 每间教室当天 14 个节次的占用情况
                  </caption>
                  <thead>
                    <tr>
                      <th scope="col">教室</th>
                      <th scope="col" className="num">
                        人数
                      </th>
                      <th scope="col" className="num">
                        座位
                      </th>
                      {data.sections.map((section) => {
                        const isCurrent = activeSection?.index === section.index;
                        return (
                          <th
                            key={section.index}
                            scope="col"
                            className={cn("num", isCurrent && "is-now")}
                            aria-current={isCurrent ? "time" : undefined}
                            aria-label={`第 ${section.index} 节 ${section.start}–${section.end}${isCurrent ? "，当前节次" : ""}`}
                            data-current-section={isCurrent ? "true" : undefined}
                            title={`${section.start}–${section.end}`}
                          >
                            <span className="matrix-index">{section.index}</span>
                            <span className="matrix-clock">{section.start}</span>
                          </th>
                        );
                      })}
                    </tr>
                  </thead>
                  <tbody>
                    {data.rooms.map((room) => (
                      <tr key={room.id}>
                        <th scope="row">
                          {room.name}
                          {room.study && <span className="badge ms-1">自</span>}
                        </th>
                        <td className="num tabular-nums">{room.occupancy ?? "—"}</td>
                        <td className="num tabular-nums">{room.seats ?? "—"}</td>
                        {room.states.map((state, index) => {
                          const course = courseAt(room.courses, index + 1);
                          const isCurrent = activeSection?.index === index + 1;
                          return (
                            <td key={index} className={cn("num", isCurrent && "is-now")}>
                              <span
                                className={`cell is-${state}`}
                                title={[
                                  `${room.name} 第 ${index + 1} 节 ${STATE_LABELS[state]}`,
                                  course ? `${course.name}（${course.teacher ?? "教师未知"}）` : "",
                                ]
                                  .filter(Boolean)
                                  .join("：")}
                              >
                                <span className="sr-only">
                                  {STATE_LABELS[state]}
                                  {course ? ` ${course.name}` : ""}
                                </span>
                              </span>
                            </td>
                          );
                        })}
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </>
          )}

          {courseCount > 0 && (
            <details className="rounded-xl border border-line bg-surface px-3 py-2">
              <summary className="flex min-h-10 cursor-pointer items-center text-xs text-ink-soft">
                课程明细（{courseCount} 条）
                <span className="disclosure-chevron ms-auto transition-transform" aria-hidden="true">
                  ▾
                </span>
              </summary>
              <div className="mt-2 max-h-[60vh] overflow-auto">
                <table className="matrix">
                  <caption className="sr-only">课程明细</caption>
                  <thead>
                    <tr>
                      <th scope="col">教室</th>
                      <th scope="col">节次</th>
                      <th scope="col">课程</th>
                      <th scope="col">教师</th>
                      <th scope="col">来源</th>
                      <th scope="col">周次</th>
                    </tr>
                  </thead>
                  <tbody>
                    {data.rooms.flatMap((room) =>
                      room.courses.map((course, index) => (
                        <tr key={`${room.id}-${course.start}-${course.end}-${course.name}-${index}`}>
                          <th scope="row">
                            {room.name}
                            {room.study && <span className="badge ms-1">自</span>}
                          </th>
                          <td className="tabular-nums">
                            {course.start === course.end
                              ? course.start
                              : `${course.start}–${course.end}`}
                          </td>
                          <td>{course.name}</td>
                          <td>{course.teacher ?? "—"}</td>
                          <td>{SOURCE_LABELS[course.source]}</td>
                          <td className="tabular-nums">{course.weeks || "—"}</td>
                        </tr>
                      )),
                    )}
                  </tbody>
                </table>
              </div>
            </details>
          )}
        </>
      )}
    </div>
  );
}
