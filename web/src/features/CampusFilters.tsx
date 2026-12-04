import { TimeField } from "../components/TimeField";
import {
  DAY_END,
  DAY_START,
  MAX_MARGIN,
  availableDurations,
  endClock,
  fitDuration,
  selectAllCampuses,
  toggleCampus,
  toggleValue,
  type CampusDraft,
} from "../lib/draft";
import { minutesOfClock } from "../lib/section-clock";
import { DEFAULT_PREFERENCES } from "../preferences";
import type { CampusDirectory } from "../types";

interface FilterProps {
  draft: CampusDraft;
  directory?: CampusDirectory;
  directoryError?: string | null;
  onChange: (next: CampusDraft) => void;
  onSubmit: () => void;
  onReset: () => void;
  problem: string | null;
  dirty?: boolean;
}

export function CampusFilters({
  draft,
  directory,
  directoryError,
  onChange,
  onSubmit,
  onReset,
  problem,
  dirty = false,
}: FilterProps) {
  const areas = directory?.campuses ?? [];
  const scope = draft.campuses.length ? new Set(draft.campuses) : null;
  const scopeAreas = scope ? areas.filter((area) => scope.has(area.id)) : areas;
  const scopeBuildings = scopeAreas.flatMap((area) => area.buildings);
  const durationOptions = availableDurations(draft.start);
  const durations = durationOptions.includes(draft.minutes)
    ? durationOptions
    : [...durationOptions, draft.minutes].sort((left, right) => left - right);
  const end = endClock(draft);
  const window = end ? `${draft.start}–${end}` : "";
  const buildingSummary = directoryError
    ? "目录不可用"
    : draft.buildings.length > 0
      ? `已选 ${draft.buildings.length} 栋`
      : `全部 ${scopeBuildings.length} 栋`;
  const advancedCount = [
    draft.roomKind !== DEFAULT_PREFERENCES.roomKind,
    draft.minFreeAfter !== DEFAULT_PREFERENCES.minFreeAfterMinutes,
    draft.maxOccupancy !== DEFAULT_PREFERENCES.maxOccupancy,
    draft.minSeats !== DEFAULT_PREFERENCES.minSeats,
    draft.requireClassAfter !== DEFAULT_PREFERENCES.requireClassAfter,
  ].filter(Boolean).length;
  const startMinutes = minutesOfClock(draft.start);
  const startInvalid =
    problem !== null &&
    (startMinutes === null ||
      startMinutes < DAY_START ||
      startMinutes + draft.minutes > DAY_END);

  const changeStart = (start: string) => {
    if (minutesOfClock(start) === null) {
      onChange({ ...draft, start });
      return;
    }
    onChange({ ...draft, start, minutes: fitDuration(start, draft.minutes) });
  };

  return (
    <form
      className="flex flex-col gap-4 rounded-xl border border-line bg-surface p-4 md:p-5"
      aria-label="教室筛选"
      noValidate
      onSubmit={(event) => {
        event.preventDefault();
        if (!problem) onSubmit();
      }}
    >
      <fieldset className="min-w-0">
        <legend className="field-label">范围</legend>
        <div className="flex flex-wrap gap-1.5">
          <button
            type="button"
            aria-pressed={draft.campuses.length === 0}
            className="chip"
            onClick={() => onChange(selectAllCampuses(draft, areas))}
          >
            全部校区
          </button>
          {areas.map((area) => (
            <button
              key={area.id}
              type="button"
              aria-pressed={draft.campuses.length > 0 && draft.campuses.includes(area.id)}
              className="chip"
              onClick={() => onChange(toggleCampus(draft, area.id, areas))}
            >
              {area.name}
            </button>
          ))}
        </div>

        {areas.length > 0 ? (
          <details className="mt-2 rounded-lg border border-line/70 bg-canvas/40 px-3 py-2">
            <summary className="flex min-h-10 cursor-pointer flex-wrap items-center gap-x-2 gap-y-1 text-xs text-ink-soft">
              <span className="font-medium text-ink">教学楼</span>
              <span>{buildingSummary}</span>
              <span className="disclosure-chevron ms-auto text-ink-soft transition-transform" aria-hidden="true">
                ▾
              </span>
            </summary>
            <div className="mt-3 flex flex-col gap-3">
              {scopeAreas.map((area) => (
                <div key={area.id} className="flex flex-col gap-1.5">
                  <span className="text-xs font-medium uppercase tracking-wide text-ink-soft/80">
                    {area.name}
                  </span>
                  <div className="flex flex-wrap gap-1.5">
                    {area.buildings.map((building) => (
                      <button
                        key={building.id}
                        type="button"
                        aria-pressed={draft.buildings.includes(building.id)}
                        className="chip"
                        title={`${building.campusName} · ${building.name}`}
                        onClick={() =>
                          onChange({
                            ...draft,
                            buildings: toggleValue(draft.buildings, building.id),
                          })
                        }
                      >
                        {building.name}
                      </button>
                    ))}
                  </div>
                </div>
              ))}
              {scopeAreas.length === 0 && (
                <p className="m-0 text-xs text-ink-soft">所选校区没有教学楼。</p>
              )}
              {draft.buildings.length > 0 && (
                <button
                  type="button"
                  className="btn btn-ghost self-start px-0"
                  onClick={() => onChange({ ...draft, buildings: [] })}
                >
                  清除教学楼选择
                </button>
              )}
            </div>
          </details>
        ) : directoryError ? (
          <p role="alert" className="m-0 mt-2 text-xs text-danger">
            教学楼目录暂时不可用，查询仍会覆盖全部校区。
          </p>
        ) : (
          <p className="m-0 mt-2 text-xs text-ink-soft">正在读取教学楼目录…</p>
        )}
      </fieldset>

      <div className="grid grid-cols-2 gap-3 md:grid-cols-[8rem_9rem_minmax(0,1fr)_auto] md:items-end">
        <label className="min-w-0">
          <span className="field-label">开始时间</span>
          <TimeField
            id="filter-start"
            value={draft.start}
            onChange={changeStart}
            describedBy={problem ? "filter-problem" : undefined}
            invalid={startInvalid}
          />
        </label>
        <label className="min-w-0">
          <span className="field-label">时长</span>
          <select
            className="input"
            value={String(draft.minutes)}
            onChange={(event) => {
              const minutes = Number(event.target.value);
              onChange({ ...draft, minutes, preferredMinutes: minutes });
            }}
          >
            {durations.map((minutes) => (
              <option key={minutes} value={minutes}>
                {minutes} 分钟
              </option>
            ))}
          </select>
        </label>
        <div className="hidden min-h-10 items-end md:col-span-1 md:flex">
          <div>
            <span className="field-label">结束时间</span>
            <span className="font-mono text-sm tabular-nums text-ink-soft">
              {end || "—"}
            </span>
          </div>
        </div>
        <div className="col-span-2 flex flex-wrap items-center gap-2 md:col-span-1">
          <button
            type="submit"
            className="btn btn-primary w-full md:w-auto"
            disabled={Boolean(problem)}
          >
            查找 {window}
          </button>
          {dirty && <span className="text-xs text-ink-soft">筛选已改动</span>}
        </div>
      </div>

      {problem && (
        <p id="filter-problem" role="alert" className="m-0 text-xs text-danger">
          {problem}
        </p>
      )}

      <details className="border-t border-line pt-3">
        <summary className="flex min-h-10 cursor-pointer flex-wrap items-center gap-2 text-xs font-medium text-ink-soft">
          更多筛选
          {advancedCount > 0 && <span className="badge">{advancedCount}</span>}
          <span className="disclosure-chevron ms-auto text-ink-soft transition-transform" aria-hidden="true">
            ▾
          </span>
        </summary>
        <div className="mt-3 grid grid-cols-2 gap-3 md:grid-cols-4">
          <label className="min-w-0">
            <span className="field-label">教室类型</span>
            <select
              className="input"
              value={draft.roomKind}
              onChange={(event) =>
                onChange({ ...draft, roomKind: event.target.value as CampusDraft["roomKind"] })
              }
            >
              <option value="any">不限</option>
              <option value="study">官方自习室</option>
              <option value="plain">普通空教室</option>
            </select>
          </label>
          <label className="min-w-0">
            <span className="field-label">结束后至少空闲（分钟）</span>
            <input
              type="number"
              className="input"
              min={0}
              max={MAX_MARGIN}
              step={5}
              value={String(draft.minFreeAfter)}
              onChange={(event) =>
                onChange({
                  ...draft,
                  minFreeAfter: event.target.value === "" ? 0 : Number(event.target.value),
                })
              }
            />
          </label>
          <label className="min-w-0">
            <span className="field-label">当前人数不超过</span>
            <input
              type="number"
              className="input"
              min={0}
              max={500}
              step={5}
              placeholder="不限"
              value={draft.maxOccupancy ?? ""}
              onChange={(event) =>
                onChange({
                  ...draft,
                  maxOccupancy: event.target.value === "" ? null : Number(event.target.value),
                })
              }
            />
          </label>
          <label className="min-w-0">
            <span className="field-label">座位数不少于</span>
            <input
              type="number"
              className="input"
              min={0}
              max={1000}
              step={10}
              placeholder="不限"
              value={draft.minSeats ?? ""}
              onChange={(event) =>
                onChange({
                  ...draft,
                  minSeats: event.target.value === "" ? null : Number(event.target.value),
                })
              }
            />
          </label>
        </div>
        <label className="mt-3 flex items-start gap-2 text-sm">
          <input
            type="checkbox"
            className="mt-1 size-4 accent-[hsl(var(--accent))]"
            checked={draft.requireClassAfter}
            onChange={(event) => onChange({ ...draft, requireClassAfter: event.target.checked })}
          />
          <span>
            结束后还有课
            <span className="block text-xs text-ink-soft">
              普通教室后无课时可能提前关闭；官方自习室不受这条限制。
            </span>
          </span>
        </label>
        <div className="mt-3 flex justify-end">
          <button type="button" className="btn btn-ghost" onClick={onReset}>
            恢复默认
          </button>
        </div>
      </details>
    </form>
  );
}
