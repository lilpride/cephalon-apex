import { useRef, useState, type ChangeEvent } from "react";
import { apiPost, getRuntimeMode } from "../api";
import { exportFullBackupJson, importCustomPackJson } from "../offlineEngine";

export default function PacksManager({
  health,
  masterSummary,
  onRefresh,
}: {
  health: any;
  masterSummary?: any;
  onRefresh: () => void;
}) {
  const [syncing, setSyncing] = useState(false);
  const [syncOut, setSyncOut] = useState<any>(null);
  const [packMsg, setPackMsg] = useState("");
  const [packErr, setPackErr] = useState("");
  const fileInputRef = useRef<HTMLInputElement | null>(null);

  const mode = health?.mode === "pc_daemon" ? "pc_daemon" : getRuntimeMode();
  const isDaemon = mode === "pc_daemon";

  async function runSync(force = false) {
    setSyncing(true);
    setPackErr("");
    try {
      const res = await apiPost<any>(`/api/packs/sync?force_download=${force}`, {});
      setSyncOut(res);
      onRefresh();
    } catch (e: any) {
      setPackErr(String(e?.message || e));
    } finally {
      setSyncing(false);
    }
  }

  async function handlePackFileChange(e: ChangeEvent<HTMLInputElement>) {
    const file = e.target.files?.[0];
    if (!file) return;
    setPackErr("");
    setPackMsg("");
    try {
      const text = await file.text();
      const res = await importCustomPackJson(text);
      setPackMsg(
        `Loaded ${file.name} into offline browser storage: ${res.items_count} items, ${res.chunks_count} RAG chunks (Patch: ${res.latest_patch})${
          res.profile_restored ? " + Tenno Profile restored!" : "."
        }`
      );
      onRefresh();
    } catch (err: any) {
      setPackErr(`Failed to import pack JSON: ${err?.message || err}`);
    } finally {
      e.target.value = "";
    }
  }

  async function handleExportBackup() {
    setPackErr("");
    setPackMsg("");
    try {
      const jsonStr = await exportFullBackupJson();
      const blob = new Blob([jsonStr], { type: "application/json" });
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `cephalon-apex-offline-backup-${new Date().toISOString().slice(0, 10)}.json`;
      document.body.appendChild(a);
      a.click();
      a.remove();
      URL.revokeObjectURL(url);
      setPackMsg("Exported portable Profile + Knowledge Pack JSON backup! AirDrop or copy it to any phone or laptop.");
    } catch (err: any) {
      setPackErr(`Export failed: ${err?.message || err}`);
    }
  }

  return (
    <section aria-labelledby="packs-heading">
      <header className="page-header">
        <div>
          <h1 id="packs-heading">Offline Knowledge Packs &amp; Heavy Mega-Pack</h1>
          <p className="page-lead">
            Two-tier offline architecture: instant <strong>Offline-First PWA</strong> (~540 KB gzipped master pack,
            auto-updated twice weekly via GitHub Actions) + downloadable <strong>Heavy Pre-Bundled Offline Mega-Pack</strong>{" "}
            with 1,134 local item/mod thumbnails &amp; full offline Wiki corpus for 100% air-gapped PC use.
          </p>
        </div>
        <span className={isDaemon ? "tag tag-jade" : "tag tag-gold"}>
          {isDaemon ? "PC DAEMON CONNECTED" : "OFFLINE PWA (NO SERVER)"}
        </span>
      </header>

      <div className="panel">
        <h2 className="panel-title">Heavy Pre-Bundled Offline Mega-Pack (Air-Gapped PC Bundle)</h2>
        <p className="page-lead" style={{ marginBottom: "0.85rem" }}>
          Want every Warframe, Weapon, Mod thumbnail, and 63 full Warframe Wiki mechanics pages stored locally on disk
          with zero internet ever needed? Download <code>wf-mega-offline-pack.tar.zst</code> from GitHub Releases and
          double-click <code>OPEN-CEPHALON-APEX-WINDOWS.bat</code> (or <code>OPEN-CEPHALON-APEX-MAC-LINUX.sh</code>).
        </p>
        <div className="grid-3">
          <div className="kpi-tile">
            <div className="kpi-label">Showcase Builds</div>
            <div className="kpi-value">
              {masterSummary?.counts?.showcase_builds?.toLocaleString() ?? "2,895"}
            </div>
            <div className="kpi-sub">
              {masterSummary?.curated_builds_count ?? 75} Curated Meta ·{" "}
              {masterSummary?.math_baseline_count ?? 2820} Math Baseline
            </div>
          </div>
          <div className="kpi-tile">
            <div className="kpi-label">Full Catalog</div>
            <div className="kpi-value">
              {(masterSummary?.counts?.warframes_full ?? masterSummary?.counts?.warframes ?? 121) +
                (masterSummary?.counts?.weapons_full ?? masterSummary?.counts?.weapons ?? 703)}
            </div>
            <div className="kpi-sub">
              121 Warframes · 703 Weapons · 1,582 Mods · 186 Arcanes
            </div>
          </div>
          <div className="kpi-tile">
            <div className="kpi-label">Auto-Sync Cadence</div>
            <div className="kpi-value">2× / Week</div>
            <div className="kpi-sub">Mondays (EDA/ETA reset) &amp; Thursdays (hotfixes)</div>
          </div>
        </div>
        <div className="btn-row">
          <a
            href="https://github.com/lilpride/cephalon-apex/releases/tag/latest-offline-pack"
            target="_blank"
            rel="noopener noreferrer"
            className="btn"
            style={{ textDecoration: "none", display: "inline-block" }}
          >
            Download Heavy Offline Mega-Pack (GitHub Releases)
          </a>
        </div>
      </div>

      <div className="panel">
        <h2 className="panel-title">Portable Browser Pack &amp; Cross-Device Backup (Laptop ↔ Phone)</h2>
        <p className="page-lead" style={{ marginBottom: "0.8rem" }}>
          Load an updated <code>wf-browser-pack.json</code> (or backup file) directly from disk into browser storage, or
          export your Tenno Profile + Knowledge Pack to transfer between PC, Mac, iPhone, and Android with zero server.
        </p>

        <input
          ref={fileInputRef}
          id="custom-pack-file-input"
          type="file"
          accept=".json,application/json"
          style={{ display: "none" }}
          onChange={handlePackFileChange}
        />

        <div className="btn-row" style={{ marginTop: 0 }}>
          <button
            id="btn-load-pack-json"
            type="button"
            className="btn"
            onClick={() => fileInputRef.current?.click()}
          >
            Load Custom Knowledge Pack (.json) from Disk
          </button>
          <button
            id="btn-export-backup-json"
            type="button"
            className="btn btn-secondary"
            onClick={handleExportBackup}
          >
            Export Profile + Offline Backup (.json)
          </button>
        </div>

        {packMsg && (
          <div className="finding-item" style={{ marginTop: "0.85rem" }}>
            <span className="tag tag-jade" style={{ marginRight: "0.45rem" }}>OK</span>
            {packMsg}
          </div>
        )}
        {packErr && (
          <div className="finding-item" role="alert" style={{ marginTop: "0.85rem" }}>
            <span className="tag tag-danger" style={{ marginRight: "0.45rem" }}>ERROR</span>
            {packErr}
          </div>
        )}
      </div>

      {health && (
        <div className="panel">
          <h2 className="panel-title">Local Offline Database Inventory</h2>
          <div className="grid-3">
            {Object.entries(health.counts || {}).map(([k, v]: any) => (
              <div key={k} className="kpi-tile">
                <div className="kpi-label">{k.replace("_", " ")}</div>
                <div className="kpi-value">{Number(v).toLocaleString()}</div>
              </div>
            ))}
          </div>

          {isDaemon && (
            <div className="btn-row">
              <button type="button" className="btn" disabled={syncing} onClick={() => runSync(false)}>
                {syncing ? "Syncing & Rebuilding Pack..." : "Rebuild Pack from Cache"}
              </button>
              <button type="button" className="btn btn-secondary" disabled={syncing} onClick={() => runSync(true)}>
                Force Live Online Sync + Repack
              </button>
            </div>
          )}
          {syncOut && (
            <div className="finding-item" style={{ marginTop: "0.85rem" }}>
              Synced &amp; packaged <strong>{syncOut.pack?.archive_path}</strong> ({syncOut.pack?.archive_size_bytes}{" "}
              bytes · SHA-256: <code className="mono">{syncOut.pack?.archive_sha256?.slice(0, 16)}…</code>)
            </div>
          )}
        </div>
      )}

      <div className="panel">
        <h2 className="panel-title">Active &amp; Downloadable Knowledge Packs</h2>
        {(health?.packs || []).length === 0 ? (
          <p className="page-lead">No .wfpack.tar.zst packs built yet.</p>
        ) : (
          health.packs.map((p: any) => (
            <div key={p.name} className="finding-item">
              <div className="finding-head">
                <strong className="mono">{p.name}</strong>
                <span className="tag tag-gold">{p.size_mb} MB</span>
              </div>
              <div className="kpi-sub">
                {isDaemon
                  ? "Ready for air-gapped transfer or Steam Deck / secondary PC installation via `wf pack-install`."
                  : "Running directly inside your browser with zero backend server required."}
              </div>
            </div>
          ))
        )}
      </div>
    </section>
  );
}
