import { useEffect, useState } from "react";
import { apiGet } from "../api";

export default function FarmingHub() {
  const [mr, setMr] = useState(18);
  const [strategy, setStrategy] = useState("left_heavy");
  const [resBoost, setResBoost] = useState(false);
  const [credBoost, setCredBoost] = useState(false);
  const [modBoost, setModBoost] = useState(false);

  const [overview, setOverview] = useState<any>(null);
  const [relicTier, setRelicTier] = useState("");
  const [relics, setRelics] = useState<any[]>([]);
  const [dropQuery, setDropQuery] = useState("Endo");
  const [drops, setDrops] = useState<any[]>([]);

  useEffect(() => {
    apiGet<any>(
      `/api/farming/overview?mr=${mr}&syndicate_strategy=${strategy}&resource_booster=${resBoost}&credit_booster=${credBoost}&mod_drop_booster=${modBoost}`
    )
      .then(setOverview)
      .catch(() => {});
  }, [mr, strategy, resBoost, credBoost, modBoost]);

  useEffect(() => {
    const tq = relicTier ? `&tier=${encodeURIComponent(relicTier)}` : "";
    apiGet<any[]>(`/api/farming/relic-ev?refinement=Radiant${tq}&limit=15`)
      .then(setRelics)
      .catch(() => {});
  }, [relicTier]);

  async function searchDrops() {
    if (dropQuery.trim().length < 2) return;
    const rows = await apiGet<any[]>(`/api/farming/drops?q=${encodeURIComponent(dropQuery)}&limit=20`);
    setDrops(rows);
  }

  useEffect(() => {
    searchDrops().catch(() => {});
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  return (
    <section aria-labelledby="farming-heading">
      <header className="page-header">
        <div>
          <h1 id="farming-heading">Farming, Leveling &amp; 4-Syndicate Command</h1>
          <p className="page-lead">
            2-minute Warframe 0→30 playbooks, 4-Syndicate zero-decay pledge math, DuckDB Relic EV over 20,150 rows,
            Vosfor Arcane Dissolution rankings, and offline drop-table search.
          </p>
        </div>
      </header>

      {overview && (
        <>
          <div className="panel">
            <h2 className="panel-title">Quick Leveling &amp; Daily Cap Playbooks</h2>
            <div className="grid-2">
              {overview.leveling_playbooks.map((p: any) => (
                <div key={p.id} className="finding-item" style={{ marginBottom: 0 }}>
                  <div className="finding-head">
                    <strong>{p.method}</strong>
                    <span className="tag tag-gold">
                      {p.time_with_booster_min}m (Booster) / {p.time_no_booster_min}m
                    </span>
                  </div>
                  <div className="kpi-sub" style={{ marginBottom: "0.45rem" }}>{p.target}</div>
                  <ul style={{ margin: 0, paddingLeft: "1.1rem", fontSize: "0.84rem", color: "var(--text-secondary)" }}>
                    {p.steps.map((s: string, i: number) => (
                      <li key={i} style={{ marginBottom: "0.2rem" }}>{s}</li>
                    ))}
                  </ul>
                </div>
              ))}
            </div>
          </div>

          <div className="grid-2" style={{ marginTop: "1.2rem" }}>
            <div className="panel">
              <h2 className="panel-title">4-Syndicate Optimal Pledge Solver</h2>
              <div className="form-grid" style={{ marginBottom: "0.9rem" }}>
                <div className="field">
                  <label htmlFor="syn-mr">Your Mastery Rank</label>
                  <input id="syn-mr" type="number" min={0} max={36} value={mr} onChange={(e) => setMr(Number(e.target.value))} />
                </div>
                <div className="field">
                  <label htmlFor="syn-strat">4-Syndicate Alignment</label>
                  <select id="syn-strat" value={strategy} onChange={(e) => setStrategy(e.target.value)}>
                    <option value="left_heavy">Left-Heavy (Steel + Veil + Suda + Arbiters)</option>
                    <option value="right_heavy">Right-Heavy (Veil + Steel + Loka + Perrin)</option>
                  </select>
                </div>
              </div>
              <p style={{ fontSize: "0.85rem", color: "var(--text-secondary)" }}>
                Daily Standing Cap: <strong className="mono">{overview.syndicate_plan.daily_standing_cap.toLocaleString()}</strong>
              </p>
              <div style={{ display: "grid", gap: "0.4rem", marginBottom: "0.8rem" }}>
                {Object.entries(overview.syndicate_plan.net_daily_standing_by_syndicate).map(([syn, val]: any) => (
                  <div key={syn} className="status-row">
                    <span>{syn}</span>
                    <span className={val >= 0 ? "status-ok" : "tag-danger"}>
                      {val >= 0 ? `+${val}` : val} / day
                    </span>
                  </div>
                ))}
              </div>
              <div className="finding-item" style={{ fontSize: "0.82rem" }}>{overview.syndicate_plan.pro_tip}</div>
            </div>

            <div className="panel">
              <h2 className="panel-title">Endgame Farm Matrix (Booster Adjusted)</h2>
              <div className="btn-row" style={{ marginTop: 0, marginBottom: "0.9rem" }}>
                <label className="tag" style={{ cursor: "pointer" }}>
                  <input type="checkbox" checked={resBoost} onChange={(e) => setResBoost(e.target.checked)} /> Resource 2x
                </label>
                <label className="tag" style={{ cursor: "pointer" }}>
                  <input type="checkbox" checked={credBoost} onChange={(e) => setCredBoost(e.target.checked)} /> Credit 2x
                </label>
                <label className="tag" style={{ cursor: "pointer" }}>
                  <input type="checkbox" checked={modBoost} onChange={(e) => setModBoost(e.target.checked)} /> Mod Drop 2x
                </label>
              </div>
              {overview.endgame_farms.map((f: any, idx: number) => (
                <div key={idx} className="finding-item">
                  <div className="finding-head">
                    <strong>{f.resource}: {f.method}</strong>
                    <span className="tag tag-jade">{f.est_per_hour}</span>
                  </div>
                  <div style={{ fontSize: "0.82rem", color: "var(--text-secondary)" }}>{f.notes}</div>
                </div>
              ))}
            </div>
          </div>
        </>
      )}

      <div className="grid-2" style={{ marginTop: "1.2rem" }}>
        <div className="panel">
          <div className="finding-head">
            <h2 className="panel-title" style={{ margin: 0 }}>DuckDB Active Radiant Relic EV</h2>
            <select aria-label="Relic Tier" value={relicTier} onChange={(e) => setRelicTier(e.target.value)}>
              <option value="">All Tiers</option>
              <option value="Lith">Lith</option>
              <option value="Meso">Meso</option>
              <option value="Neo">Neo</option>
              <option value="Axi">Axi</option>
            </select>
          </div>
          <div tabIndex={0} role="region" aria-labelledby="relic-cap" className="table-wrapper" style={{ marginTop: "0.75rem" }}>
            <table className="data-table">
              <caption id="relic-cap">Expected Ducats (Solo) &amp; 4-Player Radshare Rare Odds</caption>
              <thead>
                <tr>
                  <th scope="col">Relic</th>
                  <th scope="col">EV Ducats</th>
                  <th scope="col">Rare Drop</th>
                  <th scope="col">4p Radshare</th>
                </tr>
              </thead>
              <tbody>
                {relics.map((r) => (
                  <tr key={r.relic_name}>
                    <th scope="row">{r.relic_name}</th>
                    <td className="mono">{r.expected_ducats_solo}</td>
                    <td>{r.rare_item}</td>
                    <td className="mono">{r.radshare_4p_rare_chance_pct}%</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>

        <div className="panel">
          <h2 className="panel-title">Offline Official Drop Table Search (13,407 Entries)</h2>
          <div className="btn-row" style={{ marginTop: 0, marginBottom: "0.75rem" }}>
            <input
              id="drop-search-input"
              type="text"
              value={dropQuery}
              onChange={(e) => setDropQuery(e.target.value)}
              placeholder="Search Endo, Aya, Axi, Mod, Warframe part..."
              style={{ flex: 1 }}
            />
            <button type="button" className="btn" onClick={searchDrops}>Search Drops</button>
          </div>
          <div tabIndex={0} role="region" aria-labelledby="drops-cap" className="table-wrapper">
            <table className="data-table">
              <caption id="drops-cap">Matched official mission &amp; bounty drop locations</caption>
              <thead>
                <tr>
                  <th scope="col">Item</th>
                  <th scope="col">Location</th>
                  <th scope="col">Rot</th>
                  <th scope="col">Chance</th>
                </tr>
              </thead>
              <tbody>
                {drops.map((d, idx) => (
                  <tr key={idx}>
                    <th scope="row">{d.item_name}</th>
                    <td>{d.location}</td>
                    <td className="mono">{d.rotation}</td>
                    <td className="mono">{d.chance_pct}%</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      </div>
    </section>
  );
}
