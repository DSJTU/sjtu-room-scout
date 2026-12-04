import { PageStatus } from "../components/PageStatus";
import { clockOfTimestamp } from "../lib/section-clock";
import type { CampusBoard, CampusBuildingRef } from "../types";

const STATE_LABELS = { class: "课", closed: "关", free: "空" } as const;
const SOURCE_LABELS = { course: "本科", graduate: "研究生", borrowed: "借用" } as const;

export function CampusBoardView({
  data,
  buildings,
  buildingId,
  onChange,
  onRefresh,
  loading,
  error,
  timezone,
}: {
  data?: CampusBoard;
  buildings: CampusBuildingRef[];
  buildingId: number | null;
  onChange: (id: number) => void;
  onRefresh: () => void;
  loading: boolean;
  error?: string | null;
  timezone?: string;
}) {
  return (
    <div className="flex flex-col gap-3">
      <div className="flex flex-wrap items-end gap-2">
        <label className="min-w-[12rem] flex-1">
          <span className="field-label">教学楼</span>
          <select
            className="input"
            value={buildingId ?? ""}
            onChange={(event) => onChange(Number(event.target.value))}
          >
            {buildings.map((building) => (
              <option key={building.id} value={building.id}>
                {building.campusName} · {building.name}
              </option>
            ))}
          </select>
        </label>
        <button type="button" className="btn btn-secondary" onClick={onRefresh} disabled={loading}>
          {loading ? "刷新中…" : "刷新"}
        </button>
      </div>

      {error && <PageStatus state="error" message={error} />}
      {!error && loading && !data && <PageStatus state="loading" message="正在读取教室课表…" />}
      {data?.error && (
        <PageStatus state="error" message={`教学楼来源暂时不可用：${data.error}`} />
      )}
      {data && !data.error && (
        <>
          <p className="m-0 flex flex-wrap items-baseline gap-x-2 gap-y-1 text-xs text-ink-soft">
            <span>{data.roomCount} 间教室</span>
            <span className="tabular-nums">
              实时人数 {data.occupancyKnown}/{data.roomCount}
            </span>
            <span className="tabular-nums">
              座位 {data.capacityKnown}/{data.roomCount}
            </span>
            {data.week ? <span>第 {data.week} 教学周</span> : null}
            <span className="font-mono tabular-nums">{data.sourceDate ?? "日期未知"}</span>
            <span className="flex-1" />
            {data.fetchedAt && (
              <span className="font-mono tabular-nums">
                抓取 {clockOfTimestamp(data.fetchedAt, timezone)}
              </span>
            )}
          </p>
          {!data.courseData && (
            <p role="status" className="m-0 text-xs text-warn">
              这栋楼没有校方课表数据，空教室判定不可用。
            </p>
          )}
          <div className="flex flex-wrap items-center gap-1.5 text-[0.6875rem] text-ink-soft">
            <span className="cell is-class" /> 有课
            <span className="cell is-closed" /> 未开放
            <span className="cell is-free" /> 空闲
            <span className="ms-1">名称旁「自」为官方自习室；人数、座位紧随其后</span>
          </div>
          <div className="overflow-x-auto rounded-lg border border-line bg-surface">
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
                  {data.sections.map((section) => (
                    <th
                      key={section.index}
                      scope="col"
                      className="num"
                      title={`${section.start} 开始`}
                    >
                      <span className="matrix-index">{section.index}</span>
                      <span className="matrix-clock">{section.start}</span>
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {data.rooms.map((room) => (
                  <tr key={room.id}>
                    <th scope="row">
                      {room.name}
                      {room.study && <span className="badge ms-1">自</span>}
                    </th>
                    <td className="num font-mono tabular-nums">{room.occupancy ?? "—"}</td>
                    <td className="num font-mono tabular-nums">{room.seats ?? "—"}</td>
                    {room.states.map((state, index) => {
                      const course = room.courses.find(
                        (item) => item.start <= index + 1 && index + 1 <= item.end,
                      );
                      return (
                        <td key={index} className="num">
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
          <details className="rounded-lg border border-line bg-surface px-3 py-2">
            <summary className="cursor-pointer text-xs text-ink-soft">
              课程明细（{data.rooms.reduce((total, room) => total + room.courses.length, 0)} 条）
            </summary>
            <div className="mt-2 overflow-x-auto">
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
                        <td className="font-mono tabular-nums">
                          {course.start === course.end
                            ? course.start
                            : `${course.start}–${course.end}`}
                        </td>
                        <td>{course.name}</td>
                        <td>{course.teacher ?? "—"}</td>
                        <td>{SOURCE_LABELS[course.source]}</td>
                        <td className="font-mono tabular-nums">{course.weeks || "—"}</td>
                      </tr>
                    )),
                  )}
                </tbody>
              </table>
            </div>
          </details>
        </>
      )}
    </div>
  );
}
