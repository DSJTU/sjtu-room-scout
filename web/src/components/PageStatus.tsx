import { cn } from "../lib/cn";

export type StatusState = "loading" | "error" | "warning" | "empty" | "info";

export interface StatusAction {
  label: string;
  onClick: () => void;
}

export function PageStatus({
  state,
  message,
  detail,
  action,
}: {
  state: StatusState;
  message: string;
  detail?: string | null;
  action?: StatusAction;
}) {
  const role = state === "error" ? "alert" : "status";
  return (
    <div className={cn("status", `is-${state}`)} role={role}>
      {state === "loading" ? (
        <span className="spinner mt-0.5" aria-hidden="true" />
      ) : (
        <span className="status-mark" aria-hidden="true">
          {state === "error" ? "!" : state === "warning" ? "!" : "·"}
        </span>
      )}
      <div className="min-w-0 flex-1">
        <p className="m-0 text-sm">{message}</p>
        {detail && <p className="m-0 mt-0.5 text-xs text-ink-soft">{detail}</p>}
      </div>
      {action && (
        <button type="button" className="btn btn-secondary shrink-0" onClick={action.onClick}>
          {action.label}
        </button>
      )}
    </div>
  );
}
