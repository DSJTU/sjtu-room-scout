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

  return (
    <div className="flex min-h-dvh flex-col">
      <header className="sticky top-0 z-20 border-b border-line bg-canvas/90 backdrop-blur">
        <div className="mx-auto flex h-14 w-full max-w-page items-center gap-3 px-4 md:px-6">
          <div className="flex items-center gap-2">
            <span
              className="grid size-7 place-items-center rounded-md bg-ink text-sm font-bold text-canvas"
              aria-hidden="true"
            >
              教
            </span>
            <div className="leading-tight">
              <div className="text-sm font-semibold tracking-tight">教室侦察</div>
              <div className="text-[0.625rem] uppercase tracking-wider text-ink-soft">
                SJTU Room Scout
              </div>
            </div>
          </div>
          <SectionClock sections={clock.data?.sections} timezone={timezone} />
          <span className="flex-1" />
          <div role="tablist" aria-label="视图" className="flex rounded-md border border-line p-0.5">
            <button
              type="button"
              role="tab"
              id="tab-find"
              aria-selected={view === "find"}
              aria-controls="view-find"
              className={cn(
                "h-7 rounded px-2.5 text-xs font-medium transition-colors",
                view === "find" ? "bg-ink text-canvas" : "text-ink-soft hover:text-ink",
              )}
              onClick={() => setView("find")}
            >
              找教室
            </button>
            <button
              type="button"
              role="tab"
              id="tab-board"
              aria-selected={view === "board"}
              aria-controls="view-board"
              className={cn(
                "h-7 rounded px-2.5 text-xs font-medium transition-colors",
                view === "board" ? "bg-ink text-canvas" : "text-ink-soft hover:text-ink",
              )}
              onClick={() => setView("board")}
            >
              完整课表
            </button>
          </div>
        </div>
      </header>

      <main className="mx-auto flex w-full max-w-page flex-1 flex-col gap-5 px-4 py-6 md:px-6 md:py-8">
        <section>
          <h1 className="m-0 text-2xl font-semibold tracking-tight md:text-3xl">
            {view === "find" ? "现在，哪间教室空着？" : "一栋楼，今天的全部课表。"}
          </h1>
          <p className="m-0 mt-1.5 max-w-2xl text-sm text-ink-soft">
            {view === "find"
              ? "按时间窗和偏好查找今天的空教室。数据来自教学楼信息发布系统，只覆盖当天。"
              : "查看每间教室今天 14 个节次的占用、人数和座位，确认一整天而不是一个时间窗。"}
          </p>
          <SectionClock
            sections={clock.data?.sections}
            timezone={timezone}
            className="mt-2 inline-flex lg:hidden"
          />
        </section>

        {view === "find" ? (
          <section
            role="tabpanel"
            id="view-find"
            aria-labelledby="tab-find"
            className="flex flex-col gap-4"
          >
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
          <section role="tabpanel" id="view-board" aria-labelledby="tab-board">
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

        <footer className="mt-auto border-t border-line pt-4 text-[0.6875rem] leading-relaxed text-ink-soft">
          数据来自 ids.sjtu.edu.cn，只覆盖当天；“空闲”不代表可以预约，也不包含临时锁门、考试、保洁或活动。
          偏好保存在本机浏览器，服务器不保存用户数据。请勿频繁请求校方接口。
        </footer>
      </main>
    </div>
  );
}
