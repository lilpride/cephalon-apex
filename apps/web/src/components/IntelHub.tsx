import { useEffect, useState } from "react";
import { apiGet } from "../api";

export default function IntelHub() {
  const [patches, setPatches] = useState<any>(null);
  const [buildDate, setBuildDate] = useState("2024-01-15");
  const [staleness, setStaleness] = useState<any>(null);
  const [worldstate, setWorldstate] = useState<any>(null);
  const [marketSlug, setMarketSlug] = useState("arcane_energize");
  const [marketData, setMarketData] = useState<any>(null);

  useEffect(() => {
    apiGet<any>("/api/intel/patchlogs?limit=20").then(setPatches).catch(() => {});
    apiGet<any>("/api/intel/worldstate?online=true").then(setWorldstate).catch(() => {});
    checkStale("2024-01-15");
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  async function checkStale(dt = buildDate) {
    const res = await apiGet<any>(`/api/intel/staleness?build_date=${encodeURIComponent(dt)}`);
    setStaleness(res);
  }

  async function lookupMarket() {
    const res = await apiGet<any>(`/api/intel/market/${encodeURIComponent(marketSlug)}?online=true`);
    setMarketData(res);
  }

  return (
    <section aria-labelledby="intel-heading">
      <header className="page-header">
        <div>
          <h1 id="intel-heading">Patchnote Guard &amp; Live WorldState</h1>
          <p className="page-lead">
            Anti-Outdated-Meta guard backed by 1,575 ingested Warframe updates, plus offline-tolerant WorldState
            timers and Warframe.market v2 live pricing.
          </p>
        </div>
      </header>

      <div className="grid-2">
        <div className="panel">
          <h2 className="panel-title">Anti-Outdated-Meta Stale-Build Checker</h2>
          <p className="page-lead" style={{ marginBottom: "0.75rem" }}>
            Found a YouTube or Overframe build? Enter its date to see every landmark rework that invalidated its math.
          </p>
          <div className="btn-row" style={{ marginTop: 0 }}>
            <input
              id="stale-date-input"
              type="date"
              value={buildDate}
              onChange={(e) => setBuildDate(e.target.value)}
              style={{ maxWidth: 200 }}
            />
            <button type="button" className="btn" onClick={() => checkStale()}>
              Check Build Freshness
            </button>
          </div>
          {staleness && (
            <div style={{ marginTop: "0.9rem" }}>
              <div className="finding-head">
                <strong>Verdict:</strong>
                <span className={`tag ${staleness.status === "CURRENT" ? "tag-jade" : "tag-danger"}`}>
                  {staleness.status} ({staleness.newer_updates_count}+ updates since)
                </span>
              </div>
              {staleness.landmark_reworks_since.map((r: any) => (
                <div key={r.version} className="finding-item">
                  <div className="finding-head">
                    <strong>{r.version} — {r.title}</strong>
                    <span className="mono" style={{ fontSize: "0.76rem" }}>{r.date}</span>
                  </div>
                  <div style={{ fontSize: "0.84rem", color: "var(--text-secondary)" }}>{r.impact}</div>
                </div>
              ))}
            </div>
          )}
        </div>

        <div className="panel">
          <h2 className="panel-title">
            Live / Cached WorldState &amp; Market v2{" "}
            {worldstate && <span className="tag tag-jade">{worldstate.mode}</span>}
          </h2>
          {worldstate && (
            <div className="grid-2" style={{ marginBottom: "1rem" }}>
              <div className="kpi-tile">
                <div className="kpi-label">Cetus (Plains)</div>
                <div className="kpi-value">{worldstate.cetusCycle?.state || "—"}</div>
                <div className="kpi-sub">{worldstate.cetusCycle?.timeLeft || ""}</div>
              </div>
              <div className="kpi-tile">
                <div className="kpi-label">Cambion Drift</div>
                <div className="kpi-value">{worldstate.cambionCycle?.state || "—"}</div>
                <div className="kpi-sub">{worldstate.cambionCycle?.timeLeft || ""}</div>
              </div>
              <div className="kpi-tile">
                <div className="kpi-label">Orb Vallis</div>
                <div className="kpi-value">{worldstate.vallisCycle?.state || "—"}</div>
                <div className="kpi-sub">{worldstate.vallisCycle?.timeLeft || ""}</div>
              </div>
              <div className="kpi-tile">
                <div className="kpi-label">Duviri Spiral</div>
                <div className="kpi-value">{worldstate.duviriCycle?.state || "—"}</div>
                <div className="kpi-sub">{worldstate.voidTrader?.character || "Baro Ki'Teer"}</div>
              </div>
            </div>
          )}

          <h3 className="panel-title">Warframe.market v2 Price Probe</h3>
          <div className="btn-row" style={{ marginTop: 0 }}>
            <input
              id="market-slug"
              type="text"
              value={marketSlug}
              onChange={(e) => setMarketSlug(e.target.value)}
              placeholder="e.g. arcane_energize, molt_augmented"
              style={{ flex: 1 }}
            />
            <button type="button" className="btn" onClick={lookupMarket}>Check Price</button>
          </div>
          {marketData && (
            <div className="finding-item" style={{ marginTop: "0.75rem" }}>
              <strong>{marketData.slug}</strong> ({marketData.mode}) · Min Sell:{" "}
              <span className="mono">{marketData.min_sell_plat ?? "N/A"}p</span> · Median Top 5:{" "}
              <span className="mono">{marketData.median_top5_plat ?? "N/A"}p</span> · Online Sellers:{" "}
              <span className="mono">{marketData.online_sell_count ?? 0}</span>
            </div>
          )}
        </div>
      </div>

      {patches && (
        <div className="panel" style={{ marginTop: "1.2rem" }}>
          <h2 className="panel-title">Latest Ingested Warframe Updates (from Wiki Module:Version/data)</h2>
          <div tabIndex={0} role="region" aria-labelledby="patch-cap" className="table-wrapper">
            <table className="data-table">
              <caption id="patch-cap">Most recent official Warframe updates &amp; hotfixes in local SQLite</caption>
              <thead>
                <tr>
                  <th scope="col">Version</th>
                  <th scope="col">Release Date</th>
                  <th scope="col">Major Update</th>
                </tr>
              </thead>
              <tbody>
                {patches.recent_updates.map((p: any) => (
                  <tr key={p.version}>
                    <th scope="row">{p.version}</th>
                    <td className="mono">{p.release_date}</td>
                    <td>{p.parent_name}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </section>
  );
}
