import { useEffect, useState } from "react";
import { apiGet } from "../api";
import AlecaImportWizard from "./AlecaImportWizard";

export default function MasteryHub() {
  const [targetRank, setTargetRank] = useState(34); // LR4
  const [category, setCategory] = useState("");
  const [roadmap, setRoadmap] = useState<any>(null);

  async function loadRoadmap() {
    const q = category ? `&category=${encodeURIComponent(category)}` : "";
    const data = await apiGet<any>(`/api/progression/roadmap?target_rank=${targetRank}${q}&limit=35`);
    setRoadmap(data);
  }

  useEffect(() => {
    loadRoadmap().catch(() => {});
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [targetRank, category]);

  const pct = roadmap ? Math.min(100, Math.round((roadmap.current_xp / Math.max(1, roadmap.target_xp)) * 100)) : 0;

  return (
    <section aria-labelledby="mastery-heading">
      <header className="page-header">
        <div>
          <h1 id="mastery-heading">MR16–22 → LR4–6 Mastery Planner</h1>
          <p className="page-lead">
            Forma-ROI mastery queue, automatic Crafting-Prerequisite Guard (never sell a weapon needed to craft
            another), and guided AlecaFrame JSON/CSV profile importer.
          </p>
        </div>
        <div className="btn-row" style={{ marginTop: 0 }}>
          <select aria-label="Target Legendary Rank" value={targetRank} onChange={(e) => setTargetRank(Number(e.target.value))}>
            <option value={30}>Target: MR30 (True Master)</option>
            <option value={34}>Target: LR4</option>
            <option value={35}>Target: LR5</option>
            <option value={36}>Target: LR6</option>
          </select>
          <select aria-label="Filter Category" value={category} onChange={(e) => setCategory(e.target.value)}>
            <option value="">All Categories</option>
            <option value="Warframes">Warframes (6,000 XP)</option>
            <option value="Primary">Primary</option>
            <option value="Secondary">Secondary</option>
            <option value="Melee">Melee</option>
            <option value="Sentinels">Sentinels</option>
            <option value="Pets">Pets</option>
            <option value="Archwing">Archwing</option>
          </select>
        </div>
      </header>

      {roadmap && (
        <>
          <div className="panel">
            <div className="finding-head">
              <strong>
                {roadmap.ign} — {roadmap.current_rank} → {roadmap.target_rank} ({pct}%)
              </strong>
              <span className="mono" style={{ fontSize: "0.84rem", color: "var(--gold)" }}>
                {roadmap.current_xp.toLocaleString()} / {roadmap.target_xp.toLocaleString()} XP
              </span>
            </div>
            <div className="progress-track" style={{ margin: "0.6rem 0 1rem" }}>
              <div className="progress-fill" style={{ width: `${pct}%` }} />
            </div>
            <div className="grid-4">
              <div className="kpi-tile">
                <div className="kpi-label">XP Gap to {roadmap.target_rank}</div>
                <div className="kpi-value">{roadmap.xp_gap_to_target.toLocaleString()}</div>
                <div className="kpi-sub">Intrinsics XP left: {roadmap.remaining_intrinsics_xp.toLocaleString()}</div>
              </div>
              <div className="kpi-tile">
                <div className="kpi-label">Daily Standing Cap</div>
                <div className="kpi-value">{roadmap.daily_standing_cap.toLocaleString()}</div>
                <div className="kpi-sub">Void Trace Cap: {roadmap.void_trace_cap}</div>
              </div>
              <div className="kpi-tile">
                <div className="kpi-label">Daily Focus Cap</div>
                <div className="kpi-value">{roadmap.daily_focus_cap.toLocaleString()}</div>
                <div className="kpi-sub">Zero-lens via Thrax kills</div>
              </div>
              <div className="kpi-tile">
                <div className="kpi-label">Unmastered Catalog</div>
                <div className="kpi-value">{roadmap.remaining_unmastered_count}</div>
                <div className="kpi-sub">{roadmap.prereq_weapons_total_in_game} crafting-prereq items tracked</div>
              </div>
            </div>
          </div>

          <div className="panel">
            <h2 className="panel-title">Priority Foundry Queue (ROI &amp; Prerequisite-Safe)</h2>
            <div tabIndex={0} role="region" aria-labelledby="mastery-cap" className="table-wrapper">
              <table className="data-table">
                <caption id="mastery-cap">Recommended unmastered items sorted by XP/Forma ROI and prerequisite chains</caption>
                <thead>
                  <tr>
                    <th scope="col">Item</th>
                    <th scope="col">Category</th>
                    <th scope="col">MR Req</th>
                    <th scope="col">XP / Forma</th>
                    <th scope="col">Tags &amp; Crafting Prerequisite Guard</th>
                  </tr>
                </thead>
                <tbody>
                  {roadmap.recommended_next_queue.map((it: any) => (
                    <tr key={it.name}>
                      <th scope="row">{it.name}</th>
                      <td>{it.category}</td>
                      <td className="mono">MR{it.mastery_req}</td>
                      <td className="mono">
                        +{it.mastery_xp.toLocaleString()} ({it.forma_needed}F)
                      </td>
                      <td style={{ display: "flex", flexWrap: "wrap", gap: "0.35rem" }}>
                        {it.is_incarnon && <span className="tag tag-gold">INCARNON</span>}
                        {it.is_prime && <span className="tag">PRIME</span>}
                        {it.is_adversary && <span className="tag tag-warn">RANK 40 (5 FORMA)</span>}
                        {it.do_not_sell_prereq_for.length > 0 && (
                          <span className="tag tag-danger">
                            DO NOT SELL → crafts {it.do_not_sell_prereq_for.join(", ")}
                          </span>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        </>
      )}

      <div style={{ marginTop: "1.2rem" }}>
        <AlecaImportWizard inline onImported={() => loadRoadmap().catch(() => {})} />
      </div>
    </section>
  );
}
