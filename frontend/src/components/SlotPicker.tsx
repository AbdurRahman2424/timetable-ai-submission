import { DAYS, PERIODS, SLOT_BY_ID } from "../lib/slots";

interface SlotPickerProps {
  selected: Set<string>;
  onToggle: (slotId: string) => void;
  disabled?: boolean;
}

/** Mon-Fri x P1-P6 + evening slot chips, used to mark unavailability/closures. */
export function SlotPicker({ selected, onToggle, disabled }: SlotPickerProps) {
  return (
    <div className="slot-picker">
      {DAYS.map((day) => (
        <div className="slot-day" key={day}>
          <div className="slot-day-label">{day}</div>
          <div className="slot-chips">
            {PERIODS.map((period) => {
              const id = `${day.toUpperCase()}-${period.id}`;
              const slot = SLOT_BY_ID.get(id);
              if (!slot) return null;
              return (
                <button
                  key={id}
                  type="button"
                  disabled={disabled}
                  title={`${slot.start}–${slot.end}${slot.blocked ? " (blocked)" : ""}${
                    slot.evening ? " (evening)" : ""
                  }`}
                  className={[
                    "slot-chip",
                    selected.has(id) ? "selected" : "",
                    slot.evening ? "evening" : "",
                    slot.blocked ? "blocked" : "",
                  ]
                    .filter(Boolean)
                    .join(" ")}
                  onClick={() => onToggle(id)}
                >
                  {period.id}
                </button>
              );
            })}
          </div>
        </div>
      ))}
    </div>
  );
}
