import { cn } from "../lib/cn";

export function PageStatus({
  state,
  message,
}: {
  state: "loading" | "error" | "empty";
  message: string;
}) {
  return (
    <div
      className={cn("status", state === "error" && "is-error")}
      role={state === "error" ? "alert" : "status"}
    >
      {state === "loading" ? (
        <span className="spinner mt-1" aria-hidden="true" />
      ) : (
        <span
          className="mt-0.5 grid size-4 shrink-0 place-items-center rounded-full border border-current text-[0.625rem] font-semibold"
          aria-hidden="true"
        >
          {state === "error" ? "!" : "·"}
        </span>
      )}
      <span>{message}</span>
    </div>
  );
}
