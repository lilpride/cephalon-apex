import { useEffect, useState } from "react";
import { apiGet, getRuntimeMode, type RuntimeMode } from "./api";
import AlecaImportWizard from "./components/AlecaImportWizard";
import CodexTutor from "./components/CodexTutor";
import DailyRoutineHub from "./components/DailyRoutineHub";
import FarmingHub from "./components/FarmingHub";
import IntelHub from "./components/IntelHub";
import MasteryHub from "./components/MasteryHub";
import ModdingLab from "./components/ModdingLab";
import PacksManager from "./components/PacksManager";
import ShardComparator from "./components/ShardComparator";
import ShowcaseHub from "./components/ShowcaseHub";
import WeeklyHub from "./components/WeeklyHub";
import { getMasterPack } from "./masterOffline";
import { useNetworkMode } from "./networkMode";
import { useTennoInventory } from "./profileStore";

type SectionId =
  | "showcase"
  | "shards"
  | "daily"
  | "weekly"
  | "modding"
  | "mastery"
  | "farming"
  | "intel"
  | "tutor"
  | "packs";

const NAV_ITEMS: { id: SectionId; label: string; tag: string }[] = [
  { id: "showcase", label: "Overframe Showcase", tag: "2.9K" },
  { id: "shards", label: "5-Shard Comparator", tag: "SHARD" },
  { id: "daily", label: "Daily Routine", tag: "DAILY" },
  { id: "weekly", label: "Weekly Hub & EDA/ETA", tag: "WEEKLY" },
  { id: "modding", label: "Modding & WASM Lab", tag: "DPS" },
  { id: "mastery", label: "MR → LR4–6 Planner", tag: "XP" },
  { id: "farming", label: "Farming & Syndicates", tag: "EV" },
  { id: "intel", label: "Patch Guard & Live", tag: "LIVE" },
  { id: "tutor", label: "Codex & AI Tutor", tag: "RAG" },
  { id: "packs", label: "Knowledge Packs", tag: "PACK" },
];

export default function App() {
  const [section, setSection] = useState<SectionId>("showcase");
  const [health, setHealth] = useState<any>(null);
  const [masterSummary, setMasterSummary] = useState<any>(null);
  const [runtimeMode, setRuntimeMode] = useState<RuntimeMode>("standalone_offline");
  const [importWizardOpen, setImportWizardOpen] = useState(false);
  const [jumpBuildId, setJumpBuildId] = useState<string | null>(null);

  const { inventory, ownedCount } = useTennoInventory();
  const { isOnline, toggle: toggleNetworkMode } = useNetworkMode();

  function loadHealth() {
    getMasterPack().catch(() => {});
    apiGet<any>("/api/health")
      .then((h) => {
        setHealth(h);
        setRuntimeMode(h?.mode === "pc_daemon" ? "pc_daemon" : getRuntimeMode());
      })
      .catch(() => {});
    apiGet<any>("/api/master/summary")
      .then((m) => setMasterSummary(m))
      .catch(() => {});
  }

  useEffect(() => {
    loadHealth();
  }, []);

  const isDaemon = runtimeMode === "pc_daemon";

  function handleInspectBuild(buildId: string) {
    setJumpBuildId(buildId);
    setSection("showcase");
  }

  return (
    <div className="app-shell">
      <aside className="sidebar">
        <div className="brand-block">
          <div className="brand-title">CEPHALON APEX</div>
          <p className="brand-subtitle">MR16–22 → LR4–6 Offline Mastery System</p>
        </div>

        <nav className="nav-list" aria-label="Primary Workspaces">
          {NAV_ITEMS.map((item) => (
            <button
              key={item.id}
              id={`nav-${item.id}`}
              type="button"
              className="nav-btn"
              aria-current={section === item.id ? "page" : undefined}
              onClick={() => setSection(item.id)}
            >
              <span>{item.label}</span>
              <span className="tag">{item.tag}</span>
            </button>
          ))}
        </nav>

        <div className="status-box" style={{ marginTop: "0.25rem" }}>
          <div className="finding-head" style={{ marginBottom: "0.35rem" }}>
            <strong style={{ color: "var(--text-primary)", fontSize: "0.78rem" }}>
              Network Mode
            </strong>
            <span className={isOnline ? "tag tag-jade" : "tag tag-gold"}>
              {isOnline ? "ONLINE" : "OFFLINE"}
            </span>
          </div>
          <button
            id="btn-network-toggle"
            type="button"
            role="switch"
            aria-checked={isOnline}
            className="btn btn-secondary"
            style={{
              width: "100%",
              padding: "0.38rem 0.55rem",
              fontSize: "0.74rem",
              borderColor: isOnline ? "rgba(74, 184, 161, 0.45)" : "var(--border-strong)",
              color: isOnline ? "var(--jade)" : "var(--gold)",
            }}
            onClick={toggleNetworkMode}
            title={
              isOnline
                ? "Online Sync enabled (live WorldState, Baro, warframe.market prices). Click to switch to 100% air-gapped Offline Mode."
                : "100% Air-Gapped Offline Mode (zero external requests). Click to enable live Online Sync."
            }
          >
            {isOnline ? "● Online Sync Active — Switch Offline" : "○ Air-Gapped Offline — Switch Online"}
          </button>
        </div>

        <div className="status-box" style={{ marginTop: "0.25rem" }}>
          <div className="finding-head" style={{ marginBottom: "0.35rem" }}>
            <strong style={{ color: "var(--text-primary)", fontSize: "0.78rem" }}>
              {inventory.ign || "Tenno Profile"}
            </strong>
            <span className={ownedCount > 0 ? "tag tag-jade" : "tag"}>
              {ownedCount > 0 ? `${ownedCount} Owned` : "Guest"}
            </span>
          </div>
          <button
            id="btn-sidebar-import-aleca"
            type="button"
            className="btn"
            style={{ width: "100%", padding: "0.4rem 0.55rem", fontSize: "0.75rem" }}
            onClick={() => setImportWizardOpen(true)}
          >
            Import AlecaFrame / Gear
          </button>
        </div>

        <div className="status-box" aria-live="polite" style={{ marginTop: "0.25rem" }}>
          <div className="status-row" style={{ marginTop: 0 }}>
            <span>Runtime</span>
            <span className={isDaemon ? "status-ok" : "tag-gold"}>
              {isDaemon ? "PC DAEMON" : "OFFLINE PWA"}
            </span>
          </div>
          {masterSummary?.counts && (
            <>
              <div className="status-row">
                <span>Builds (Meta+YT)</span>
                <span>
                  {masterSummary.counts.showcase_builds?.toLocaleString() ?? "2,931"} (
                  {(masterSummary.curated_builds_count ?? 75) + (masterSummary.community_builds_count ?? 36)})
                </span>
              </div>
              <div className="status-row">
                <span>Frames / Weapons</span>
                <span>
                  {masterSummary.counts.warframes_full ?? masterSummary.counts.warframes ?? 121} /{" "}
                  {masterSummary.counts.weapons_full ?? masterSummary.counts.weapons ?? 703}
                </span>
              </div>
            </>
          )}
          {health?.counts && (
            <div className="status-row">
              <span>Patchlogs / RAG</span>
              <span>
                {health.counts.patchlogs} / {health.counts.knowledge_chunks}
              </span>
            </div>
          )}
        </div>
      </aside>

      <main className="main-content">
        {section === "showcase" && (
          <ShowcaseHub
            onOpenImportWizard={() => setImportWizardOpen(true)}
            initialBuildId={jumpBuildId}
            onClearInitialBuildId={() => setJumpBuildId(null)}
          />
        )}
        {section === "shards" && <ShardComparator />}
        {section === "daily" && (
          <DailyRoutineHub onNavigateWeekly={() => setSection("weekly")} />
        )}
        {section === "weekly" && (
          <WeeklyHub
            onOpenImportWizard={() => setImportWizardOpen(true)}
            onInspectBuild={handleInspectBuild}
          />
        )}
        {section === "modding" && <ModdingLab />}
        {section === "mastery" && <MasteryHub />}
        {section === "farming" && <FarmingHub />}
        {section === "intel" && <IntelHub />}
        {section === "tutor" && <CodexTutor />}
        {section === "packs" && (
          <PacksManager health={health} masterSummary={masterSummary} onRefresh={loadHealth} />
        )}
      </main>

      <AlecaImportWizard
        open={importWizardOpen}
        onClose={() => setImportWizardOpen(false)}
        onImported={() => loadHealth()}
      />
    </div>
  );
}
