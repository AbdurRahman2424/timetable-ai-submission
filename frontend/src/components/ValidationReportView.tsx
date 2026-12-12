import type { ValidationReport } from "../types";
import { formatCount, humanizeKey } from "../lib/format";

type ListTone = "danger" | "warn" | "info";

const LIST_META: Record<ListTone, { title: string; empty: string }> = {
  danger: { title: "Errors", empty: "No errors found." },
  warn: { title: "Warnings", empty: "No warnings." },
  info: { title: "Info", empty: "No notes." },
};

export function ValidationReportView({ report }: { report: ValidationReport }) {
  const counts = Object.entries(report.counts ?? {});

  return (
    <div className="validation">
      {counts.length > 0 && (
        <div className="chip-row">
          {counts.map(([key, value]) => (
            <span className="count-chip" key={key}>
              <span>{humanizeKey(key)}</span>
              <strong>{formatCount(value)}</strong>
            </span>
          ))}
        </div>
      )}

      <ReportList tone="danger" items={report.errors ?? []} />
      <ReportList tone="warn" items={report.warnings ?? []} />
      <ReportList tone="info" items={report.infos ?? []} />
    </div>
  );
}

function ReportList({ tone, items }: { tone: ListTone; items: string[] }) {
  const meta = LIST_META[tone];
  return (
    <div className={`report-list ${tone}`}>
      <header>
        <span>{meta.title}</span>
        <span className="report-count">{items.length}</span>
      </header>
      {items.length === 0 ? (
        <p className="empty">{meta.empty}</p>
      ) : (
        <ul>
          {items.map((item, index) => (
            <li key={`${tone}-${index}`}>{item}</li>
          ))}
        </ul>
      )}
    </div>
  );
}
