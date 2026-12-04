import {
  DURATIONS,
  MAX_MARGIN,
  endClock,
  selectAllCampuses,
  toggleCampus,
  toggleValue,
  type CampusDraft,
} from "../lib/draft";
import type { CampusDirectory } from "../types";

interface FilterProps {
  draft: CampusDraft;
  directory?: CampusDirectory;
  directoryError?: string | null;
  onChange: (next: CampusDraft) => void;
  onSubmit: () => void;
  onSave: () => void;
  onReset: () => void;
  saved: boolean;
  problem: string | null;
}

export function CampusFilters({
  draft,
  directory,
  directoryError,
  onChange,
  onSubmit,
  onSave,
  onReset,
  saved,
  problem,
}: FilterProps) {
  const areas = directory?.campuses ?? [];
  const scope = draft.campuses.length ? new Set(draft.campuses) : null;
  const scopeAreas = scope ? areas.filter((area) => scope.has(area.id)) : areas;
  const scopeBuildings = scopeAreas.flatMap((area) => area.buildings);
  const names = new Map(scopeBuildings.map((building) => [building.id, building.name]));
  const durations: number[] = (DURATIONS as readonly number[]).includes(draft.minutes)
    ? [...DURATIONS]
    : [...DURATIONS, draft.minutes].sort((left, right) => left - right);
  const window = endClock(draft) ? `${draft.start}–${endClock(draft)}` : "";
  const scopeText =
    draft.buildings.length > 0
      ? `只查 ${draft.buildings.map((id) => names.get(id) ?? id).join("、")}`
      : scopeBuildings.length > 0
        ? `查询${draft.campuses.length ? "所选校区" : "全部校区"}的 ${scopeBuildings.length} 栋教学楼。`
        : directoryError
          ? "教学楼目录不可用，查询仍会覆盖全部校区。"
          : areas.length > 0
            ? "所选校区没有教学楼，请重新选择校区。"
            : "正在读取教学楼目录…";

  return (
    <form
      className="flex flex-col gap-4 border-b border-line pb-5"
      aria-label="教室筛选"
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
        {scopeBuildings.length > 0 && (
          <div className="mt-2 flex flex-wrap gap-1.5" aria-label="教学楼">
            {scopeBuildings.map((building) => (
              <button
                key={building.id}
                type="button"
                aria-pressed={draft.buildings.includes(building.id)}
                className="chip"
                title={`${building.campusName} · ${building.name}`}
                onClick={() =>
                  onChange({ ...draft, buildings: toggleValue(draft.buildings, building.id) })
                }
              >
                {building.name}
              </button>
            ))}
          </div>
        )}
        <p className="m-0 mt-2 text-xs text-ink-soft">{scopeText}</p>
      </fieldset>

      <div className="grid grid-cols-2 gap-3 md:grid-cols-3 xl:grid-cols-6">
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
          <span className="field-label">开始时间</span>
          <input
            type="time"
            className="input"
            value={draft.start}
            onChange={(event) => onChange({ ...draft, start: event.target.value })}
          />
        </label>
        <label className="min-w-0">
          <span className="field-label">时长</span>
          <select
            className="input"
            value={String(draft.minutes)}
            onChange={(event) => onChange({ ...draft, minutes: Number(event.target.value) })}
          >
            {durations.map((minutes) => (
              <option key={minutes} value={minutes}>
                {minutes} 分钟
              </option>
            ))}
          </select>
        </label>
        <label className="min-w-0">
          <span className="field-label">结束后至少空出</span>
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

      <label className="flex items-start gap-2 text-sm">
        <input
          type="checkbox"
          className="mt-1 accent-[hsl(var(--accent))]"
          checked={draft.requireClassAfter}
          onChange={(event) => onChange({ ...draft, requireClassAfter: event.target.checked })}
        />
        <span>
          结束后还有课
          <span className="block text-xs text-ink-soft">
            普通空教室后面排着课，才不会被提前锁门；官方自习室本来就开到晚上，不受这条限制。
          </span>
        </span>
      </label>

      <div className="flex flex-wrap items-center gap-2">
        <button type="submit" className="btn btn-primary" disabled={Boolean(problem)}>
          查找 {window}
        </button>
        <button
          type="button"
          className="btn btn-secondary"
          onClick={onSave}
          disabled={Boolean(problem)}
        >
          保存为默认
        </button>
        <button type="button" className="btn btn-secondary" onClick={onReset}>
          重置
        </button>
        {saved && (
          <span role="status" className="text-xs text-ink-soft">
            已保存为默认。
          </span>
        )}
      </div>
      {problem && (
        <p role="alert" className="m-0 text-xs text-danger">
          {problem}
        </p>
      )}
      {directoryError && (
        <p role="alert" className="m-0 text-xs text-danger">
          {directoryError}
        </p>
      )}
    </form>
  );
}
