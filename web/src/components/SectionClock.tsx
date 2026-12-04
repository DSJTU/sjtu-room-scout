import { useEffect, useState } from "react";
import { cn } from "../lib/cn";
import {
  clockMinutes,
  sectionLabel,
  sectionMoment,
  type SectionSlot,
} from "../lib/section-clock";

function useNow(intervalMs: number): Date {
  const [now, setNow] = useState(() => new Date());
  useEffect(() => {
    const id = setInterval(() => setNow(new Date()), intervalMs);
    return () => clearInterval(id);
  }, [intervalMs]);
  return now;
}

/** The live class section in the masthead. The server owns the timetable. */
export function SectionClock({
  sections,
  timezone,
  className = "inline-flex",
}: {
  sections?: SectionSlot[];
  timezone?: string;
  className?: string;
}) {
  const now = useNow(15_000);
  if (!sections?.length) return null;
  const moment = sectionMoment(sections, clockMinutes(now, timezone));
  if (!moment) return null;
  return (
    <span
      className={cn(
        "items-center gap-1.5 whitespace-nowrap text-xs text-ink-soft",
        className,
      )}
      title="当前节次"
    >
      <span className="size-1.5 rounded-full bg-accent" aria-hidden="true" />
      {sectionLabel(moment)}
    </span>
  );
}
