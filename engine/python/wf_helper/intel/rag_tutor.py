"""3-Tier Hybrid Offline/Online RAG Tutor (FTS5 + sqlite-vec RRF -> Optional Web Search -> Pluggable LLM)."""

from __future__ import annotations

import os
import re
from pathlib import Path
from typing import Any

from wf_helper.db.schema import open_core_db, serialize_f32
from wf_helper.ingest.pack_manager import LocalEmbedder


def _sanitize_fts_query(query: str) -> str:
    tokens = [re.sub(r"[^A-Za-z0-9_]+", "", t) for t in query.split()]
    clean = [t for t in tokens if len(t) >= 2]
    return " OR ".join(clean[:10]) if clean else "warframe"


def hybrid_offline_retrieve(
    db_path: Path,
    query: str,
    limit: int = 6,
    use_onnx: bool = True,
) -> list[dict[str, Any]]:
    """Reciprocal Rank Fusion (RRF) over local SQLite FTS5 + sqlite-vec (100% offline)."""
    if not db_path.exists():
        return []
    conn = open_core_db(db_path)

    # 1. FTS5 BM25 search
    fts_q = _sanitize_fts_query(query)
    fts_rows = conn.execute(
        """
        SELECT c.rowid, c.chunk_id, c.source, c.category, c.title, c.patch_version, c.url, c.body
        FROM knowledge_fts f
        JOIN knowledge_chunks c ON c.rowid = f.rowid
        WHERE knowledge_fts MATCH ?
        ORDER BY bm25(knowledge_fts)
        LIMIT ?
        """,
        (fts_q, limit * 2),
    ).fetchall()

    # 2. Vector KNN search via sqlite-vec
    embedder = LocalEmbedder(use_onnx=use_onnx)
    qvec = embedder.embed_texts([query])[0]
    vec_rows = conn.execute(
        """
        SELECT c.rowid, c.chunk_id, c.source, c.category, c.title, c.patch_version, c.url, c.body, v.distance
        FROM knowledge_vec v
        JOIN knowledge_chunks c ON c.rowid = v.rowid
        WHERE v.embedding MATCH ? AND k = ?
        ORDER BY v.distance
        """,
        (serialize_f32(qvec), limit * 2),
    ).fetchall()
    conn.close()

    # 3. Reciprocal Rank Fusion (k=60)
    k = 60.0
    fused: dict[str, dict[str, Any]] = {}
    for rank, r in enumerate(fts_rows, start=1):
        cid = r["chunk_id"]
        entry = fused.setdefault(
            cid,
            {
                "chunk_id": cid,
                "source": r["source"],
                "category": r["category"],
                "title": r["title"],
                "patch_version": r["patch_version"],
                "url": r["url"],
                "body": r["body"],
                "rrf_score": 0.0,
                "matched_by": [],
            },
        )
        entry["rrf_score"] += 1.0 / (k + rank)
        entry["matched_by"].append("fts5")

    for rank, r in enumerate(vec_rows, start=1):
        cid = r["chunk_id"]
        entry = fused.setdefault(
            cid,
            {
                "chunk_id": cid,
                "source": r["source"],
                "category": r["category"],
                "title": r["title"],
                "patch_version": r["patch_version"],
                "url": r["url"],
                "body": r["body"],
                "rrf_score": 0.0,
                "matched_by": [],
            },
        )
        entry["rrf_score"] += 1.0 / (k + rank)
        entry["matched_by"].append("vector")

    ranked = sorted(fused.values(), key=lambda x: -float(x["rrf_score"]))
    return ranked[:limit]


def online_web_search_warframe(query: str, max_results: int = 4) -> list[dict[str, str]]:
    """Optional online web search fallback via ddgs scoped to Warframe official/community sources."""
    try:
        from ddgs import DDGS

        scoped = f"warframe {query}"
        with DDGS() as ddgs:
            results = list(ddgs.text(scoped, max_results=max_results))
        return [
            {
                "title": str(r.get("title", "")),
                "url": str(r.get("href", "")),
                "snippet": str(r.get("body", "")),
            }
            for r in results
        ]
    except Exception as exc:  # noqa: BLE001
        return [{"title": "Online search unavailable", "url": "", "snippet": str(exc)}]


def ask_tutor(
    db_path: Path,
    question: str,
    allow_web_search: bool = False,
    llm_provider: str = "none",  # "none" (pure offline grounded) | "ollama" | "gemini"
    ollama_model: str = "llama3.2",
    use_onnx: bool = True,
) -> dict[str, Any]:
    """Answer a Warframe mastery question using 100% offline hybrid RAG + optional online/LLM synthesis."""
    local_hits = hybrid_offline_retrieve(db_path, question, limit=5, use_onnx=use_onnx)
    web_hits = online_web_search_warframe(question, max_results=3) if allow_web_search else []

    context_blocks = [
        f"[{i+1}] {h['title']} ({h['source']} | {h['patch_version']})\n{h['body'][:650]}"
        for i, h in enumerate(local_hits)
    ]
    if web_hits:
        context_blocks.extend(
            f"[Web {i+1}] {w['title']} ({w['url']})\n{w['snippet']}"
            for i, w in enumerate(web_hits)
        )

    synthesis_mode = "offline_deterministic_rag"
    answer_md = ""

    if llm_provider == "ollama":
        try:
            from openai import OpenAI

            client = OpenAI(base_url=os.environ.get("OLLAMA_BASE_URL", "http://127.0.0.1:11434/v1"), api_key="ollama")
            resp = client.chat.completions.create(
                model=ollama_model,
                messages=[
                    {
                        "role": "system",
                        "content": "You are Cephalon Apex, an LR5 Warframe mastery coach. Answer strictly from the provided 2026 context with concise math and citations [1], [2].",
                    },
                    {"role": "user", "content": f"Question: {question}\n\nContext:\n" + "\n\n".join(context_blocks)},
                ],
                temperature=0.2,
            )
            answer_md = resp.choices[0].message.content or ""
            synthesis_mode = f"ollama:{ollama_model}"
        except Exception as exc:  # noqa: BLE001
            answer_md = f"(Ollama unavailable: {exc} — falling back to offline grounded citations)\n\n"
    elif llm_provider == "gemini" and os.environ.get("GEMINI_API_KEY"):
        try:
            from google import genai

            gclient = genai.Client()
            resp = gclient.models.generate_content(
                model="gemini-2.5-flash",
                contents="You are Cephalon Apex, an LR5 Warframe mastery coach. Answer concisely using citations [1], [2] from:\n\n"
                + "\n\n".join(context_blocks)
                + f"\n\nQuestion: {question}",
            )
            answer_md = resp.text or ""
            synthesis_mode = "gemini-2.5-flash"
        except Exception as exc:  # noqa: BLE001
            answer_md = f"(Gemini API unavailable: {exc} — falling back to offline grounded citations)\n\n"

    if not answer_md or answer_md.startswith("("):
        # Deterministic 100% offline zero-LLM structured answer with direct citations
        lines = [f"### Grounded Knowledge Matches for: *{question}*\n"]
        if not local_hits:
            lines.append("No local Knowledge Pack entries matched. Run `wf sync` or install a `.wfpack.tar.zst` pack.")
        for i, h in enumerate(local_hits[:3], start=1):
            snippet = h["body"][:420].strip()
            if len(h["body"]) > 420:
                snippet += "..."
            lines.append(f"**[{i}] {h['title']}** *({h['category']} · {h['patch_version']})*\n> {snippet}\n")
        if web_hits:
            lines.append("#### Live Web Search Supplements")
            for w in web_hits:
                lines.append(f"- **{w['title']}**: {w['snippet']} ({w['url']})")
        answer_md += "\n".join(lines)

    return {
        "question": question,
        "synthesis_mode": synthesis_mode,
        "answer_markdown": answer_md,
        "local_citations": [
            {
                "chunk_id": h["chunk_id"],
                "title": h["title"],
                "category": h["category"],
                "source": h["source"],
                "patch_version": h["patch_version"],
                "url": h["url"],
                "matched_by": h["matched_by"],
                "rrf_score": round(float(h["rrf_score"]), 5),
            }
            for h in local_hits
        ],
        "web_results": web_hits,
    }
