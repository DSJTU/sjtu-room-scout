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
  draftFromPreferences,
  draftProblem,
  preferencesFromDraft,
  sameQuery,
  type CampusDraft,
} from "./lib/draft";
import { campusDateLabel } from "./lib/section-clock";
import { cn } from "./lib/cn";
import { loadPreferences, savePreferences, type Preferences } from "./preferences";

const BOARD_KEY = ["board"] as const;
// The campus clock is fixed to China Standard Time. The server confirms it,
// but the first render must not wait for an upstream teaching-week request.
const CAMPUS_TIMEZONE = "Asia/Shanghai";

export function App() {
  const queryClient = useQueryClient();
  const [view, setView] = useState<"find" | "board">("find");
  const [preferences, setPreferences] = useState<Preferences>(() => loadPreferences());
  const [draft, setDraft] = useState<CampusDraft>(() =>
    draftFromPreferences(preferences, new Date(), CAMPUS_TIMEZONE),
  );
  const [applied, setApplied] = useState<CampusDraft>(draft);
  const [boardBuilding, setBoardBuilding] = useState<number | null>(null);
  const [saved, setSaved] = useState(false);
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

  const appliedQuery = useMemo(() => availabilityRequest(applied), [applied]);
  const availability = useQuery({
    queryKey: ["availability", appliedQuery],
    queryFn: ({ signal }) => fetchAvailability(appliedQuery, signal),
    enabled: view === "find",
    refetchInterval: view === "find" ? 90_000 : false,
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
  const saveDraft = () => {
    try {
      const next = preferencesFromDraft(draft);
      savePreferences(next);
      setPreferences(next);
      setSaveError(null);
      setSaved(true);
    } catch (error) {
      setSaved(false);
      setSaveError(error instanceof Error ? error.message : "保存失败。");
    }
  };
  const resetDraft = () => {
    const next = draftFromPreferences(preferences, new Date(), timezone);
    setDraft(next);
    setApplied(next);
    setSaved(false);
    setSaveError(null);
  };
  const submit = () => {
    if (problem) return;
    if (sameQuery(draft, applied)) {
      void availability.refetch();
      return;
    }
    setApplied({ ...draft });
    setSaved(false);
  };
  const boardError = board.isError
    ? board.error.message
    : refreshBoard.isError
      ? refreshBoard.error.message
      : null;
  const boardLoading = board.isPending || refreshBoard.isPending;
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
            <CampusFilters
              draft={draft}
              directory={directory.data}
              directoryError={directoryError}
              onChange={(next) => {
                setDraft(next);
                setSaved(false);
                setSaveError(null);
              }}
              onSubmit={submit}
              onSave={saveDraft}
              onReset={resetDraft}
              saved={saved}
              problem={problem}
            />
            {saveError && (
              <p role="alert" className="m-0 text-xs text-danger">
                保存默认值失败：{saveError}
              </p>
            )}
            {availability.isPending ? (
              <PageStatus state="loading" message="正在读取教室占用…" />
            ) : availability.isError ? (
              <PageStatus state="error" message={`读取教室失败：${availability.error.message}`} />
            ) : availability.data ? (
              <>
                <CampusResults data={availability.data} timezone={timezone} />
                {dirty && (
                  <p className="m-0 text-xs text-ink-soft">
                    筛选条件已改动，点「查找」刷新结果。
                  </p>
                )}
              </>
            ) : null}
          </section>
        ) : (
          <section aria-label="教学楼课表">
            {directory.isPending ? (
              <PageStatus state="loading" message="正在读取教学楼目录…" />
            ) : buildings.length === 0 ? (
              <PageStatus
                state="error"
                message={directory.data?.error ?? "暂时读不到教学楼目录。"}
              />
            ) : (
              <CampusBoardView
                data={board.data}
                buildings={buildings}
                buildingId={boardBuilding}
                onChange={(id) => {
                  refreshBoard.reset();
                  setBoardBuilding(id);
                }}
                onRefresh={() => {
                  if (boardBuilding !== null) refreshBoard.mutate(boardBuilding);
                }}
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
