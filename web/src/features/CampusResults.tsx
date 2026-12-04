import { PageStatus } from "../components/PageStatus";
import { friendlySourceError } from "../lib/errors";
import {
  RESULT_SORT_LABEL,
  freeAfterLabel,
  groupRooms,
  nextArrangement,
  occupancyLabel,
  resultCountLabel,
  roomMeta,
} from "../lib/results";
import { clockOfTimestamp } from "../lib/section-clock";
import type { CampusAvailability } from "../types";

interface ResultProps {
  data: CampusAvailability;
  timezone?: string;
  refreshing?: boolean;
  stale?: boolean;
  onRefresh: () => void;
  onRetry: () => void;
  onUseNow: () => void;
  onRelax: (patch: { requireClassAfter?: boolean; minFreeAfter?: number }) => void;
  onOpenBoard: (buildingId: number) => void;
}

export function CampusResultsSkeleton() {
  return (
    <div className="flex flex-col gap-3" role="status" aria-busy="true">
      <span className="sr-only">正在读取教室占用…</span>
      <div className="flex items-center justify-between gap-3" aria-hidden="true">
        <span className="h-6 w-28 animate-pulse rounded bg-line/70 motion-reduce:animate-none" />
        <span className="h-4 w-24 animate-pulse rounded bg-line/50 motion-reduce:animate-none" />
      </div>
      <div
        className="h-3 w-56 animate-pulse rounded bg-line/40 motion-reduce:animate-none"
        aria-hidden="true"
      />
      <div className="flex flex-col gap-2" aria-hidden="true">
        {[0, 1, 2].map((row) => (
          <div
            key={row}
            className="grid grid-cols-[minmax(0,1fr)_auto] gap-3 border-b border-line/50 py-3.5 md:grid-cols-[minmax(0,1fr)_9.5rem_14rem_5rem]"
          >
            <div className="flex flex-col gap-1.5">
              <span className="h-4 w-28 animate-pulse rounded bg-line/60 motion-reduce:animate-none" />
              <span className="h-3 w-20 animate-pulse rounded bg-line/40 motion-reduce:animate-none" />
            </div>
            <span className="h-4 w-20 animate-pulse rounded bg-line/50 motion-reduce:animate-none" />
            <span className="h-4 w-28 animate-pulse rounded bg-line/40 motion-reduce:animate-none" />
            <span className="h-4 w-10 animate-pulse rounded bg-line/50 motion-reduce:animate-none" />
          </div>
        ))}
      </div>
    </div>
  );
}

export function CampusResults({
  data,
  timezone,
  refreshing = false,
  stale = false,
  onRefresh,
  onRetry,
  onUseNow,
  onRelax,
  onOpenBoard,
}: ResultProps) {
  if (data.error) {
    const error = friendlySourceError(data.code);
    return (
      <PageStatus
        state="error"
        message={error.message}
        detail={error.detail}
        action={{ label: "重试", onClick: onRetry }}
      />
    );
  }

  const missing = data.buildings.filter((item) => !item.courseData && !item.error);
  const groups = groupRooms(data.rooms);
  const count = resultCountLabel(data);
  const updated = clockOfTimestamp(data.fetchedAt, timezone);

  return (
    <div className="flex flex-col gap-3" aria-busy={refreshing}>
      <div className="flex flex-col gap-1">
        <div className="flex flex-wrap items-baseline gap-x-3 gap-y-1">
          <h2 className="m-0 text-lg font-semibold tracking-tight" aria-live="polite">
            {count}
          </h2>
          <span className="text-xs tabular-nums text-ink-soft">
            {data.window.start}–{data.window.end}
            {data.week ? ` · 第 ${data.week} 教学周` : " · 教学周未知"}
          </span>
          <span className="flex-1" />
          <button
            type="button"
            className="btn btn-ghost"
            onClick={onRefresh}
            disabled={refreshing}
          >
            {refreshing ? "刷新中…" : "刷新"}
          </button>
        </div>
        <p className="m-0 flex flex-wrap gap-x-2 gap-y-1 text-xs text-ink-soft">
          <span>{RESULT_SORT_LABEL}</span>
          <span aria-hidden="true">·</span>
          <span className="tabular-nums">更新于 {updated}</span>
        </p>
      </div>

      {stale && (
        <PageStatus
          state="warning"
          message="这个查询时间窗已经结束。"
          detail="结果对应过去的时间窗，已停止自动刷新。"
          action={{ label: "按现在重新查找", onClick: onUseNow }}
        />
      )}

      {data.warnings.length > 0 && (
        <div
          role="status"
          className="rounded-lg border border-warn/30 bg-warn/5 px-3 py-2 text-xs leading-relaxed text-warn"
        >
          {data.warnings.map((warning) => (
            <p key={warning} className="m-0">
              {warning}
            </p>
          ))}
        </div>
      )}

      {missing.length > 0 && (
        <p className="m-0 text-xs leading-relaxed text-ink-soft">
          {missing.map((item) => item.name).join("、")} 没有校方课表数据，不参与筛选。
        </p>
      )}

      {data.rooms.length === 0 ? (
        <div className="rounded-xl border border-line bg-surface px-4 py-5">
          <p className="m-0 text-sm font-medium">这个时间窗没有符合条件的教室。</p>
          <p className="m-0 mt-1 text-xs leading-relaxed text-ink-soft">
            可以关闭「结束后有课」、清除余量限制，或者调整开始时间和教学楼范围。
          </p>
          <div className="mt-3 flex flex-wrap gap-2">
            <button
              type="button"
              className="btn btn-secondary"
              onClick={() => onRelax({ requireClassAfter: false })}
            >
              关闭结束后有课
            </button>
            <button
              type="button"
              className="btn btn-secondary"
              onClick={() => onRelax({ minFreeAfter: 0 })}
            >
              清除余量限制
            </button>
          </div>
        </div>
      ) : (
        <div className="flex flex-col gap-4">
          {groups.map((group) => (
            <section key={group.key} aria-label={`${group.campusName} ${group.buildingName}`}>
              <div className="flex flex-wrap items-baseline gap-x-2 gap-y-1 border-t border-line pt-3">
                <h3 className="m-0 text-sm font-semibold">{group.buildingName}</h3>
                <span className="text-xs text-ink-soft">
                  {group.campusName} · {group.rooms.length} 间
                </span>
                <span className="flex-1" />
                <button
                  type="button"
                  className="inline-flex min-h-10 items-center text-xs font-medium text-ink-soft transition-colors hover:text-ink"
                  onClick={() => onOpenBoard(group.buildingId)}
                >
                  整栋课表 →
                </button>
              </div>
              <ol className="m-0 list-none p-0" aria-label={`${group.buildingName} 符合条件的教室`}>
                {group.rooms.map((room) => {
                  const next = nextArrangement(room);
                  return (
                    <li key={`${room.buildingId}-${room.id}`} className="room-row">
                      <div className="min-w-0">
                        <div className="flex items-baseline gap-1.5">
                          <strong className="truncate text-sm font-medium">{room.name}</strong>
                          {room.study && <span className="badge">自习室</span>}
                        </div>
                        <span className="block truncate text-xs text-ink-soft">
                          {roomMeta(room)}
                        </span>
                      </div>
                      <div className="room-window">
                        <span className="block text-sm font-medium tabular-nums">
                          可用至 {room.freeUntil}
                        </span>
                        <span className="block text-xs text-ink-soft">
                          {freeAfterLabel(room)}
                        </span>
                      </div>
                      <div className="min-w-0 text-xs">
                        <span className="block text-sm">{next.label}</span>
                        {next.detail && (
                          <span className="block truncate text-ink-soft">{next.detail}</span>
                        )}
                      </div>
                      <div className="room-occupancy text-xs tabular-nums">
                        {occupancyLabel(room)}
                      </div>
                    </li>
                  );
                })}
              </ol>
            </section>
          ))}
        </div>
      )}

      <p className="m-0 text-xs leading-relaxed text-ink-soft">
        人数、座位缺失时显示「未知」，且不参与对应筛选。结果按推荐排序，不代表可以预约。
      </p>
    </div>
  );
}
