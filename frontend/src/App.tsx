import { useEffect, useState, type ReactNode } from "react";
import * as api from "./api";
import { ComparePage } from "./pages/ComparePage";
import { DatasetPage } from "./pages/DatasetPage";
import { ManualEditPage } from "./pages/ManualEditPage";
import { ReschedulePage } from "./pages/ReschedulePage";
import { RoomsPage } from "./pages/RoomsPage";
import { RunPage } from "./pages/RunPage";
import { TimetablePage } from "./pages/TimetablePage";

function NavIcon({ children }: { children: ReactNode }) {
  return (
    <svg className="nav-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      {children}
    </svg>
  );
}

const TABS = [
  {
    id: "dataset",
    label: "Dataset",
    icon: (
      <NavIcon>
        <ellipse cx="12" cy="5" rx="7" ry="3" />
        <path d="M5 5v14c0 1.7 3.1 3 7 3s7-1.3 7-3V5" />
        <path d="M5 12c0 1.7 3.1 3 7 3s7-1.3 7-3" />
      </NavIcon>
    ),
  },
  {
    id: "rooms",
    label: "Dataset Viewer",
    icon: (
      <NavIcon>
        <rect x="5" y="3" width="14" height="18" rx="1" />
        <path d="M9 21v-4h6v4" />
        <path d="M9 7h2M13 7h2M9 11h2M13 11h2" />
      </NavIcon>
    ),
  },
  {
    id: "run",
    label: "Run",
    icon: (
      <NavIcon>
        <path d="M7 4l13 8-13 8z" />
      </NavIcon>
    ),
  },
  {
    id: "compare",
    label: "Compare Results",
    icon: (
      <NavIcon>
        <path d="M6 20V10M12 20V4M18 20v-7" />
      </NavIcon>
    ),
  },
  {
    id: "timetable",
    label: "Timetable",
    icon: (
      <NavIcon>
        <rect x="4" y="5" width="16" height="16" rx="2" />
        <path d="M4 10h16M8 3v4M16 3v4" />
      </NavIcon>
    ),
  },
  {
    id: "reschedule",
    label: "Re-schedule",
    icon: (
      <NavIcon>
        <path d="M20 12a8 8 0 1 1-2.3-5.6" />
        <path d="M20 4v5h-5" />
      </NavIcon>
    ),
  },
  {
    id: "edit",
    label: "Manual Edit",
    icon: (
      <NavIcon>
        <path d="M4 20l4-1L20 7l-3-3L5 16l-1 4z" />
      </NavIcon>
    ),
  },
] as const;

type TabId = (typeof TABS)[number]["id"];

function tabFromHash(): TabId {
  const hash = window.location.hash.replace("#", "");
  return TABS.some((tab) => tab.id === hash) ? (hash as TabId) : "dataset";
}

export default function App() {
  const [tab, setTab] = useState<TabId>(() => tabFromHash());
  const [timetableRunId, setTimetableRunId] = useState<string | null>(null);
  const [apiOnline, setApiOnline] = useState<boolean | null>(null);

  useEffect(() => {
    const onHashChange = () => setTab(tabFromHash());
    window.addEventListener("hashchange", onHashChange);
    return () => window.removeEventListener("hashchange", onHashChange);
  }, []);

  useEffect(() => {
    let cancelled = false;
    api
      .health()
      .then((health) => {
        if (!cancelled) setApiOnline(health.status === "ok");
      })
      .catch(() => {
        if (!cancelled) setApiOnline(false);
      });
    return () => {
      cancelled = true;
    };
  }, []);

  function navigate(next: TabId) {
    setTab(next);
    window.location.hash = next;
  }

  function openInTimetable(runId: string) {
    setTimetableRunId(runId);
    navigate("timetable");
  }

  const activeTab = TABS.find((item) => item.id === tab) ?? TABS[0];

  return (
    <div className="app app-shell">
      <aside className="sidebar">
        <div className="brand">
          <div className="brand-mark" aria-hidden="true">TT</div>
          <div className="brand-text">
            <h1>Timetable Studio</h1>
            <p>Bahria University Lahore · BSCS</p>
          </div>
        </div>

        <nav className="side-nav" aria-label="Sections">
          <div className="side-nav-label">Workspace</div>
          {TABS.map((item) => (
            <button
              key={item.id}
              type="button"
              className={`side-tab${tab === item.id ? " active" : ""}`}
              aria-current={tab === item.id ? "page" : undefined}
              onClick={() => navigate(item.id)}
            >
              <span className="nav-icon-wrap">{item.icon}</span>
              <span>{item.label}</span>
            </button>
          ))}
        </nav>

        <div className="sidebar-foot">
          <div className={`backend-status${apiOnline === false ? " offline" : ""}`}>
            <span className="status-dot" aria-hidden="true" />
            <div>
              <strong>{apiOnline === null ? "Checking API…" : apiOnline ? "API connected" : "API offline"}</strong>
              <span>FastAPI · localhost:8000</span>
            </div>
          </div>
        </div>
      </aside>

      <div className="main-column">
        <header className="topbar">
          <div className="crumbs">
            <span>Workspace</span>
            <span aria-hidden="true">/</span>
            <strong>{activeTab.label}</strong>
          </div>
          <div className="topbar-pill">
            <span className="status-dot" aria-hidden="true" />
            Fall 2026 · BSCS
          </div>
        </header>

        <main className="app-main">
          <div className="tab-panel" hidden={tab !== "dataset"}>
            <DatasetPage />
          </div>
          <div className="tab-panel" hidden={tab !== "rooms"}>
            <RoomsPage />
          </div>
          <div className="tab-panel" hidden={tab !== "run"}>
            <RunPage />
          </div>
          <div className="tab-panel" hidden={tab !== "compare"}>
            <ComparePage />
          </div>
          <div className="tab-panel" hidden={tab !== "timetable"}>
            <TimetablePage initialRunId={timetableRunId} />
          </div>
          <div className="tab-panel" hidden={tab !== "reschedule"}>
            <ReschedulePage onOpenRun={openInTimetable} />
          </div>
          <div className="tab-panel" hidden={tab !== "edit"}>
            <ManualEditPage />
          </div>
        </main>

        <footer className="app-footer">
          <div className="footer-inner">
            <span>Complex Computing Problem · Assignment 3</span>
            <span>
              Frontend calls <code>/api</code> · backend expected at{" "}
              <code>http://localhost:8000</code>
            </span>
          </div>
        </footer>
      </div>
    </div>
  );
}
