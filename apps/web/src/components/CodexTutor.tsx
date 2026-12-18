import { useState } from "react";
import { apiPost } from "../api";

const STARTER_PROMPTS = [
  "How does enemy armor cap 2700 work after Jade Shadows?",
  "How do I level a Warframe 0 to 30 in 2 minutes?",
  "How do I keep 4 syndicates maxed without negative decay?",
  "Explain multiplicative GunCO vs additive Serration dilution",
  "How does Catalyzing Shields + Brief Respite shield gating math work?",
];

export default function CodexTutor() {
  const [question, setQuestion] = useState(STARTER_PROMPTS[0]);
  const [allowWeb, setAllowWeb] = useState(false);
  const [provider, setProvider] = useState("none");
  const [res, setRes] = useState<any>(null);
  const [busy, setBusy] = useState(false);

  async function ask(q = question) {
    setBusy(true);
    try {
      const data = await apiPost<any>("/api/tutor/ask", {
        question: q,
        allow_web_search: allowWeb,
        llm_provider: provider,
      });
      setRes(data);
    } finally {
      setBusy(false);
    }
  }

  return (
    <section aria-labelledby="tutor-heading">
      <header className="page-header">
        <div>
          <h1 id="tutor-heading">Codex &amp; Hybrid Offline/Online AI Tutor</h1>
          <p className="page-lead">
            Instant 100% offline Reciprocal Rank Fusion (SQLite FTS5 + <code>sqlite-vec</code> ONNX embeddings), with
            optional online web search escalation and pluggable Local Ollama / Gemini synthesis.
          </p>
        </div>
      </header>

      <div className="panel">
        <div className="btn-row" style={{ marginTop: 0, marginBottom: "0.85rem" }}>
          {STARTER_PROMPTS.map((p) => (
            <button
              key={p}
              type="button"
              className="btn btn-secondary"
              style={{ fontSize: "0.78rem", padding: "0.38rem 0.65rem" }}
              onClick={() => {
                setQuestion(p);
                ask(p);
              }}
            >
              {p}
            </button>
          ))}
        </div>

        <div className="field">
          <label htmlFor="tutor-q">Ask Cephalon Apex</label>
          <input
            id="tutor-q"
            type="text"
            value={question}
            onChange={(e) => setQuestion(e.target.value)}
            onKeyDown={(e) => e.key === "Enter" && ask()}
          />
        </div>

        <div className="btn-row">
          <button id="btn-ask-tutor" type="button" className="btn" disabled={busy} onClick={() => ask()}>
            {busy ? "Searching Knowledge Pack..." : "Ask Offline Knowledge Pack"}
          </button>
          <label className="tag" style={{ display: "inline-flex", alignItems: "center", gap: "0.35rem", cursor: "pointer" }}>
            <input type="checkbox" checked={allowWeb} onChange={(e) => setAllowWeb(e.target.checked)} />
            Enable Online Web Search (ddgs)
          </label>
          <select aria-label="Synthesis Mode" value={provider} onChange={(e) => setProvider(e.target.value)} style={{ maxWidth: 320 }}>
            <option value="none">Zero-LLM Offline Citations (Default)</option>
            <option value="ollama">Local Ollama (127.0.0.1:11434)</option>
            <option value="gemini">Gemini API (if GEMINI_API_KEY set)</option>
          </select>
        </div>
      </div>

      {res && (
        <div className="panel">
          <div className="finding-head">
            <h2 className="panel-title" style={{ margin: 0 }}>Grounded Answer</h2>
            <span className="tag tag-jade">{res.synthesis_mode}</span>
          </div>
          <div style={{ marginTop: "0.75rem", display: "grid", gap: "0.55rem", fontSize: "0.9rem" }}>
            {String(res.answer_markdown || "")
              .split("\n")
              .filter((ln) => ln.trim().length > 0)
              .map((line, idx) => {
                const clean = line.replace(/\*\*/g, "").replace(/\*/g, "");
                if (line.startsWith("### ")) {
                  return <h3 key={idx} style={{ margin: "0.2rem 0", color: "var(--gold)", fontSize: "1rem" }}>{clean.slice(4)}</h3>;
                }
                if (line.startsWith("#### ")) {
                  return <h4 key={idx} style={{ margin: "0.4rem 0 0.1rem", color: "var(--jade)", fontSize: "0.92rem" }}>{clean.slice(5)}</h4>;
                }
                if (line.startsWith("> ")) {
                  return (
                    <blockquote
                      key={idx}
                      style={{
                        margin: 0,
                        padding: "0.55rem 0.85rem",
                        borderLeft: "3px solid var(--border-strong)",
                        background: "var(--bg-input)",
                        color: "var(--text-secondary)",
                        borderRadius: "4px",
                      }}
                    >
                      {clean.slice(2)}
                    </blockquote>
                  );
                }
                return <p key={idx} style={{ margin: 0, fontWeight: line.startsWith("**[") ? 600 : 400 }}>{clean}</p>;
              })}
          </div>

          <h3 className="panel-title" style={{ marginTop: "1.25rem" }}>
            Offline Knowledge Pack Citations ({res.local_citations.length})
          </h3>
          {res.local_citations.map((c: any) => (
            <div key={c.chunk_id} className="finding-item">
              <div className="finding-head">
                <strong>{c.title}</strong>
                <span className="tag">
                  {c.category} · {c.matched_by.join("+")} · RRF {c.rrf_score}
                </span>
              </div>
              <div className="kpi-sub">
                Source: {c.source} · Patch: {c.patch_version}
              </div>
            </div>
          ))}
        </div>
      )}
    </section>
  );
}
