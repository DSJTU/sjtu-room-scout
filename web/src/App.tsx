import { useEffect, useMemo, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { fetchAvailability, fetchBoard, fetchClock, fetchDirectory } from "./api";
import { PageStatus } from "./components/PageStatus";
import { SectionClock } from "./components/SectionClock";
import { CampusBoardView } from "./features/CampusBoard";
import { CampusFilters } from "./features/CampusFilters";
import { CampusResults } from "./features/CampusResults";
import {
  availabilityRequest,
  defaultWindow,
  draftFromPreferences,
  draftProblem,
  endClock,
  isDayEnded,
  preferencesFromDraft,
  sameQuery,
  type CampusDraft,
} from "./lib/draft";
import { friendlyError, friendlySourceError } from "./lib/errors";
import { isWindowStale } from "./lib/results";
import { campusDateLabel } from "./lib/section-clock";
import { useNow } from "./lib/use-now";
import { cn } from "./lib/cn";
import { DEFAULT_PREFERENCES, loadPreferences, savePreferences, type Preferences } from "./preferences";

const BOARD_KEY = ["board"] as const;
// The campus clock is fixed to China Standard Time. The server confirms it,
// but the first render must not wait for an upstream teaching-week request.
const CAMPUS_TIMEZONE = "Asia/Shanghai";

export function App() {
  const queryClient = useQueryClient();
  const [view, setView] = useState<"find" | "board">("find");
  const [preferences, setPreferences] = useState<Preferences>(() => loadPreferences());
  const now = useNow(15_000);
  const [draft, setDraft] = useState<CampusDraft>(() =>
    draftFromPreferences(preferences, now, CAMPUS_TIMEZONE),
  );
  const [applied, setApplied] = useState<CampusDraft>(draft);
  const [boardBuilding, setBoardBuilding] = useState<number | null>(null);
  const [saveError, setSaveError] = useState<string | null>(null);

  const clock = useQuery({
    queryKey: ["clock"],
    queryFn: ({ signal }) => fetchClock(signal),
    staleTime: 5 * 60_000,
    refetchInterval: 10 * 60_000,
    retry: false,
  });
  const directory = useQuery({
    queryKey: ["directory"],
    queryFn: ({ signal }) => fetchDirectory(signal),
    staleTime: 10 * 60_000,
    retry: false,
  });

  const timezone = clock.data?.timezone ?? CAMPUS_TIMEZONE;
  const buildings = useMemo(
    () => (directory.data?.campuses ?? []).flatMap((area) => area.buildings),
    [directory.data],
  );

  const dayEnded = isDayEnded(now, timezone);
  const appliedEnd = endClock(applied);
  const appliedStale = appliedEnd
    ? isWindowStale({ start: applied.start, end: appliedEnd }, now, timezone)
    : false;
  const appliedQuery = useMemo(() => availabilityRequest(applied), [applied]);
  const availability = useQuery({
    queryKey: ["availability", appliedQuery],
    queryFn: ({ signal }) => fetchAvailability(appliedQuery, signal),
    enabled: view === "find" && !dayEnded,
    refetchInterval: view === "find" && !dayEnded && !appliedStale ? 90_000 : false,
    retry: false,
  });
  const board = useQuery({
    queryKey: [...BOARD_KEY, boardBuilding],
    queryFn: ({ signal }) => fetchBoard(boardBuilding!, false, signal),
    enabled: view === "board" && boardBuilding !== null,
    refetchInterval: view === "board" ? 120_000 : false,
    retry: false,
  });
  const refreshBoard = useMutation({
    mutationFn: (building: number) => fetchBoard(building, true),
    onSuccess: (value, building) => {
      queryClient.setQueryData([...BOARD_KEY, building], value);
    },
  });

  useEffect(() => {
    if (buildings.length === 0) return;
    if (boardBuilding !== null && buildings.some((item) => item.id === boardBuilding)) return;
    const first = buildings[0];
    if (first) setBoardBuilding(first.id);
  }, [boardBuilding, buildings]);

  const problem = draftProblem(draft);
  const dirty = !sameQuery(draft, applied);
  const directoryError =
    directory.data?.error ?? (directory.isError ? directory.error.message : null);
  const persist = (next: CampusDraft) => {
    try {
      const value = preferencesFromDraft(next);
      savePreferences(value);
      setPreferences(value);
      setSaveError(null);
    } catch (error) {
      setSaveError(error instanceof Error ? error.message : "保存失败。");
    }
  };
  const resetDraft = () => {
    const next = draftFromPreferences(DEFAULT_PREFERENCES, now, timezone);
    setDraft(next);
    setApplied(next);
    persist(next);
  };
  const relax = (patch: { requireClassAfter?: boolean; minFreeAfter?: number }) => {
    const next = { ...applied, ...patch };
    setDraft(next);
    setApplied(next);
    persist(next);
  };
  const searchNow = () => {
    const window = defaultWindow(now, applied.preferredMinutes ?? applied.minutes, timezone);
    const next = { ...applied, start: window.start, minutes: window.minutes };
    setDraft(next);
    setApplied(next);
    persist(next);
  };
  const openBoard = (buildingId: number) => {
    refreshBoard.reset();
    setBoardBuilding(buildingId);
    setView("board");
  };
  const submit = () => {
    if (problem || dayEnded) return;
    const next = { ...draft };
    persist(next);
    if (sameQuery(draft, applied)) {
      void availability.refetch();
      return;
    }
    setApplied(next);
  };
  const boardError = board.isError
    ? friendlyError(board.error)
    : refreshBoard.isError
      ? friendlyError(refreshBoard.error)
      : null;
  const boardLoading = board.isPending || refreshBoard.isPending;
  const retryBoard = () => {
    if (boardBuilding === null) return;
    if (board.isError) {
      void board.refetch();
    } else {
      refreshBoard.mutate(boardBuilding);
    }
  };
  const directoryIssue = directory.isError
    ? friendlyError(directory.error)
    : directory.data?.error
      ? friendlySourceError(directory.data.code)
      : null;
  const availabilityError = availability.isError
    ? friendlyError(availability.error)
    : null;
  const staleWindow = availability.data
    ? isWindowStale(availability.data.window, now, timezone)
    : false;
  const dateLabel = campusDateLabel(clock.data?.date, timezone);
  const weekLabel = clock.data?.week ? `第 ${clock.data.week} 教学周` : "教学周未知";

  return (
    <div className="flex min-h-dvh flex-col">
      <header className="sticky top-0 z-30 border-b border-line bg-canvas/90 backdrop-blur">
        <div className="mx-auto flex h-14 w-full max-w-page items-center gap-3 px-4 md:px-6">
          <div className="flex min-w-0 items-center gap-2.5">
            <span
              className="grid size-8 shrink-0 place-items-center rounded-lg bg-ink text-sm font-bold text-canvas"
              aria-hidden="true"
            >
              教
            </span>
            <span className="truncate text-sm font-semibold tracking-tight">教室侦察</span>
          </div>
          <span className="flex-1" />
          <nav
            aria-label="视图"
            className="flex shrink-0 rounded-lg border border-line bg-surface p-0.5"
          >
            <button
              type="button"
              aria-current={view === "find" ? "page" : undefined}
              className={cn(
                "flex min-h-11 items-center justify-center rounded-md px-3 text-xs font-medium transition-colors md:min-h-9",
                view === "find" ? "bg-ink text-canvas" : "text-ink-soft hover:text-ink",
              )}
              onClick={() => setView("find")}
            >
              找教室
            </button>
            <button
              type="button"
              aria-current={view === "board" ? "page" : undefined}
              className={cn(
                "flex min-h-11 items-center justify-center rounded-md px-3 text-xs font-medium transition-colors md:min-h-9",
                view === "board" ? "bg-ink text-canvas" : "text-ink-soft hover:text-ink",
              )}
              onClick={() => setView("board")}
            >
              完整课表
            </button>
          </nav>
        </div>
      </header>

      <main className="mx-auto flex w-full max-w-page flex-1 flex-col gap-5 px-4 py-6 md:px-6 md:py-8">
        <section className="flex flex-col gap-2">
          <div className="flex flex-wrap items-baseline gap-x-3 gap-y-1">
            <h1 className="m-0 text-2xl font-semibold tracking-tight">
              {view === "find" ? "找空教室" : "教学楼课表"}
            </h1>
            {dateLabel && (
              <span className="text-xs text-ink-soft">
                {dateLabel} · {weekLabel}
              </span>
            )}
          </div>
          <p className="m-0 flex flex-wrap items-center gap-x-3 gap-y-1 text-sm text-ink-soft">
            <span>
              {view === "find"
                ? "按时间窗查找今天的空教室。"
                : "查看每间教室今天的 14 个节次。"}
            </span>
            <SectionClock sections={clock.data?.sections} timezone={timezone} />
          </p>
        </section>

        {view === "find" ? (
          <section aria-label="教室搜索" className="flex flex-col gap-4">
            {dayEnded ? (
              <PageStatus
                state="warning"
                message="今天的查询已结束。"
                detail="校方节次数据到 22:00 为止，明天 08:00 后再来。"
                action={{ label: "查看完整课表", onClick: () => setView("board") }}
              />
            ) : (
              <>
                <CampusFilters
                  draft={draft}
                  directory={directory.data}
                  directoryError={directoryIssue?.message ?? directoryError}
                  onChange={(next) => {
                    setDraft(next);
                    setSaveError(null);
                  }}
                  onSubmit={submit}
                  onReset={resetDraft}
                  problem={problem}
                  dirty={dirty}
                />
                {saveError && (
                  <p role="alert" className="m-0 text-xs text-danger">
                    本机偏好保存失败：{saveError}
                  </p>
                )}
                {availability.isPending ? (
                  <PageStatus state="loading" message="正在读取教室占用…" />
                ) : availabilityError ? (
                  <PageStatus
                    state="error"
                    message={availabilityError.message}
                    detail={availabilityError.detail}
                    action={{ label: "重试", onClick: () => void availability.refetch() }}
                  />
                ) : availability.data ? (
                  <CampusResults
                    data={availability.data}
                    timezone={timezone}
                    refreshing={availability.isFetching && !availability.isPending}
                    stale={staleWindow}
                    onRefresh={() => void availability.refetch()}
                    onRetry={() => void availability.refetch()}
                    onUseNow={searchNow}
                    onRelax={relax}
                    onOpenBoard={openBoard}
                  />
                ) : null}
              </>
            )}
          </section>
        ) : (
          <section aria-label="教学楼课表">
            {directory.isPending ? (
              <PageStatus state="loading" message="正在读取教学楼目录…" />
            ) : buildings.length === 0 ? (
              <PageStatus
                state="error"
                message={directoryIssue?.message ?? "暂时读不到教学楼目录。"}
                detail={directoryIssue?.detail}
                action={{ label: "重试", onClick: () => void directory.refetch() }}
              />
            ) : (
              <CampusBoardView
                data={board.data}
                now={now}
                buildings={buildings}
                buildingId={boardBuilding}
                onChange={(id) => {
                  refreshBoard.reset();
                  setBoardBuilding(id);
                }}
                onRefresh={() => {
                  if (boardBuilding !== null) refreshBoard.mutate(boardBuilding);
                }}
                onRetry={retryBoard}
                loading={boardLoading}
                error={boardError}
                timezone={timezone}
              />
            )}
          </section>
        )}

        <footer className="mt-auto border-t border-line pt-4 text-xs leading-relaxed text-ink-soft">
          数据来自 ids.sjtu.edu.cn，仅覆盖当天；空闲不代表可以预约。偏好仅保存在本机浏览器。
        </footer>
      </main>
    </div>
  );
}
