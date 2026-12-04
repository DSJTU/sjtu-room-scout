import { PageStatus } from "../components/PageStatus";
import { clockOfTimestamp } from "../lib/section-clock";
import type { CampusAvailability } from "../types";

function durationLabel(minutes: number): string {
  const hours = Math.floor(minutes / 60);
  const rest = minutes % 60;
  if (hours && rest) return `${hours} 小时 ${rest} 分`;
  if (hours) return `${hours} 小时`;
  return `${rest} 分`;
}

export function CampusResults({
  data,
  timezone,
}: {
  data: CampusAvailability;
  timezone?: string;
}) {
  if (data.error) {
    return (
      <PageStatus
        state="error"
        message={`教学楼来源暂时不可用：${data.error}。这不代表没有空教室。`}
      />
    );
  }
  const missing = data.buildings.filter((item) => !item.courseData && !item.error);
  return (
    <div className="flex flex-col gap-2.5">
      <p className="m-0 flex flex-wrap items-baseline gap-x-2 gap-y-1 text-xs text-ink-soft">
        <span className="font-mono tabular-nums">
          {data.window.start}–{data.window.end}
        </span>
        {data.week ? <span>第 {data.week} 教学周</span> : <span>教学周未知</span>}
        <span className="flex-1" />
        <span>
          {data.total} 间符合条件
          {data.truncated ? `，显示前 ${data.rooms.length} 间` : ""}
        </span>
        <span className="font-mono tabular-nums">
          抓取 {clockOfTimestamp(data.fetchedAt, timezone)}
        </span>
      </p>
      {data.warnings.map((warning) => (
        <p key={warning} role="status" className="m-0 text-xs text-warn">
          {warning}
        </p>
      ))}
      {missing.length > 0 && (
        <p className="m-0 text-xs text-ink-soft">
          {missing.map((item) => item.name).join("、")} 没有校方课表数据，不参与筛选。
        </p>
      )}
      {data.rooms.length === 0 ? (
        <div className="rounded-lg border border-line bg-surface px-4 py-5">
          <p className="m-0 text-sm">这个时间窗没有符合条件的教室。</p>
          <p className="m-0 mt-1 text-xs text-ink-soft">
            可以缩短时长、减小余量、放宽人数上限，或关闭「结束后还有课」。
          </p>
        </div>
      ) : (
        <ol className="m-0 list-none border-t border-line p-0" aria-label="符合条件的教室">
          {data.rooms.map((room) => (
            <li key={`${room.buildingId}-${room.id}`} className="room-row">
              <div className="min-w-0">
                <strong className="flex items-baseline gap-1.5 truncate text-sm font-medium">
                  {room.name}
                  {room.study && <span className="badge">自习室</span>}
                </strong>
                <span className="block truncate text-xs text-ink-soft">
                  {room.buildingName} · {room.floor}
                  {room.seats !== null ? ` · ${room.seats} 座` : ""}
                </span>
              </div>
              <div className="room-window font-mono text-xs tabular-nums">
                {room.windowStart}–{room.freeUntil}
                <span className="block text-[0.6875rem] text-ink-soft">
                  可用 {durationLabel(room.freeMinutes)}
                </span>
              </div>
              <div className="text-xs">
                {room.nextKind === "class" ? "下一节" : room.nextKind === "closed" ? "闭楼" : "之后"}
                <span className="block text-[0.6875rem] text-ink-soft">
                  {room.nextCourse ?? room.nextLabel}
                </span>
              </div>
              <div className="room-occupancy font-mono text-xs tabular-nums">
                {room.occupancy === null ? "—" : `${room.occupancy} 人`}
              </div>
            </li>
          ))}
        </ol>
      )}
      <p className="m-0 text-[0.6875rem] leading-relaxed text-ink-soft">
        人数来自教学楼系统的实时统计，只作参考；缺失时显示「—」，不用 0
        代替，设置人数上限时人数未知的教室不参与。座位数来自校方教室详情，缺失时不参与座位筛选。
      </p>
    </div>
  );
}
