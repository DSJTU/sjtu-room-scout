import { formatClock, minutesOfClock } from "../lib/section-clock";

/** A controlled 24-hour HH:mm field. Keeps the UI out of locale-dependent AM/PM. */
export function TimeField({
  id,
  value,
  onChange,
  describedBy,
  invalid,
}: {
  id: string;
  value: string;
  onChange: (value: string) => void;
  describedBy?: string;
  invalid?: boolean;
}) {
  return (
    <input
      id={id}
      type="text"
      inputMode="text"
      autoComplete="off"
      autoCapitalize="off"
      spellCheck={false}
      maxLength={5}
      placeholder="HH:mm"
      pattern="([01]?[0-9]|2[0-3]):[0-5][0-9]"
      className="input font-mono tabular-nums"
      value={value}
      aria-invalid={invalid || undefined}
      aria-describedby={describedBy}
      onChange={(event) => onChange(event.target.value)}
      onBlur={() => {
        const minutes = minutesOfClock(value);
        if (minutes !== null) onChange(formatClock(minutes));
      }}
    />
  );
}
