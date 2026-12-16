"""Cat 1 Non-Circular Multi-System Blind Pooling, Blind HTML UI, Hole-Filling & LOU Audit.

Grounded in Deep Research §2, §3, §4 (Guardrails 1-4), and §6 Phase 2-3 & Phase 5.
"""

from __future__ import annotations

import argparse
import json
import math
import random
import re
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

from eval.experiments.komazawa_gms_2026.cat1_gt.query_pack import Cat1QuerySpec, load_and_validate_queries
from eval.experiments.komazawa_gms_2026.cat1_gt.subject_catalog import (
    DEFAULT_OUTPUT_PATH as DEFAULT_CATALOG_PATH,
    EXPERIMENT_DIR,
    SubjectCard,
    SubjectCatalog,
    build_subject_catalog,
)
from eval.experiments.komazawa_gms_2026.run_lineage import init_run_dir, promote_run, register_artifact
from eval.kansai_metrics import condensed_ndcg_at_k, ndcg_at_k

DEFAULT_SCREENING_PROMPT_PATH = EXPERIMENT_DIR / "prompts" / "screening_batch_prompt.md"


def _tokenize_ja_en(text: str) -> list[str]:
    """Mixed Japanese character-bigram + alphanumeric word tokenizer for independent BM25."""
    cleaned = re.sub(r"\s+", " ", (text or "").lower()).strip()
    tokens: list[str] = re.findall(r"[a-z0-9]{2,}", cleaned)
    jp_runs = re.findall(r"[\u3040-\u30ff\u4e00-\u9fff]+", cleaned)
    for run in jp_runs:
        if len(run) == 1:
            tokens.append(run)
        else:
            tokens.extend(run[i : i + 2] for i in range(len(run) - 1))
    return tokens


def bm25_search_subjects(
    query: str,
    subjects: list[SubjectCard],
    *,
    top_k: int = 15,
    k1: float = 1.5,
    b: float = 0.75,
) -> list[str]:
    """Independent Okapi BM25 lexical search over 153 non-seminar :Subject cards."""
    if not subjects or not query.strip():
        return []
    docs_tokens: list[list[str]] = []
    df: Counter[str] = Counter()
    for sub in subjects:
        doc_text = " ".join([sub.name, " ".join(sub.group_labels), sub.description, sub.objectives])
        toks = _tokenize_ja_en(doc_text)
        docs_tokens.append(toks)
        for t in set(toks):
            df[t] += 1

    n_docs = len(subjects)
    avgdl = sum(len(t) for t in docs_tokens) / max(1, n_docs)
    q_tokens = _tokenize_ja_en(query)
    if not q_tokens:
        return []

    scored: list[tuple[float, str]] = []
    for sub, toks in zip(subjects, docs_tokens):
        tf = Counter(toks)
        dl = len(toks)
        score = 0.0
        for qt in q_tokens:
            if qt not in tf:
                continue
            idf = math.log((n_docs - df[qt] + 0.5) / (df[qt] + 0.5) + 1.0)
            freq = tf[qt]
            denom = freq + k1 * (1.0 - b + b * (dl / max(1e-9, avgdl)))
            score += idf * (freq * (k1 + 1.0)) / max(1e-9, denom)
        if score > 0:
            scored.append((score, sub.subject_key))

    scored.sort(key=lambda x: (-x[0], x[1]))
    return [skey for _, skey in scored[:top_k]]


def build_2pass_screening_batches(
    queries: list[Cat1QuerySpec],
    subjects: list[SubjectCard],
    *,
    batch_size: int = 22,
    seed: int = 42,
) -> list[dict[str, Any]]:
    """Split 153 subjects into ~22-subject batches across 2 permuted passes (Deep Research §4 G3)."""
    if batch_size < 1:
        raise ValueError("batch_size must be >= 1")
    n_batches = math.ceil(len(subjects) / batch_size)
    rng = random.Random(seed)
    batches: list[dict[str, Any]] = []

    for q in queries:
        pass1_order = list(subjects)
        pass2_order = list(reversed(subjects))
        rng.shuffle(pass2_order)
        for pass_idx, ordered in ((1, pass1_order), (2, pass2_order)):
            for b_idx in range(n_batches):
                chunk = ordered[b_idx * batch_size : (b_idx + 1) * batch_size]
                batches.append(
                    {
                        "question_id": q.question_id,
                        "question": q.question,
                        "nuggets_memo": q.nuggets_memo,
                        "pass_index": pass_idx,
                        "batch_index": b_idx + 1,
                        "total_batches": n_batches,
                        "subjects": [
                            {
                                "subject_key": s.subject_key,
                                "name": s.name,
                                "groups": s.group_labels,
                                "description": s.description[:280],
                                "objectives": s.objectives[:200],
                            }
                            for s in chunk
                        ],
                    }
                )
    return batches


def build_blind_pool(
    queries: list[Cat1QuerySpec],
    catalog: SubjectCatalog,
    *,
    pre_seeds: dict[str, list[str]] | None = None,
    system_runs: dict[str, dict[str, list[str]]] | None = None,
    llm_candidates: dict[str, list[str]] | None = None,
    num_dummies: int = 2,
    seed: int = 2026,
) -> dict[str, Any]:
    """Merge 5 independent sources per query, inject attention dummies, strip provenance, shuffle."""
    rng = random.Random(seed)
    valid_keys = {s.subject_key for s in catalog.subjects}
    all_keys_sorted = sorted(valid_keys)

    pool_by_qid: dict[str, dict[str, Any]] = {}
    for q in queries:
        qid = q.question_id
        sources_by_subj: dict[str, list[str]] = defaultdict(list)

        def _add(src_name: str, keys: list[str]) -> None:
            for k in keys:
                if k in valid_keys and src_name not in sources_by_subj[k]:
                    sources_by_subj[k].append(src_name)

        if pre_seeds and qid in pre_seeds:
            _add("human_pre_seed", pre_seeds[qid])

        if system_runs:
            for sys_name, q_map in system_runs.items():
                if qid in q_map:
                    _add(f"system:{sys_name}", q_map[qid][:15])

        # Independent lexical BM25 (original + paraphrases)
        _add("bm25_lexical", bm25_search_subjects(q.question, catalog.subjects, top_k=15))
        for p_idx, para in enumerate(q.paraphrases, start=1):
            _add(f"bm25_paraphrase_{p_idx}", bm25_search_subjects(para, catalog.subjects, top_k=10))

        if llm_candidates and qid in llm_candidates:
            _add("cross_family_llm", llm_candidates[qid])

        # Inject attention-check dummies from outside the pool (Deep Research §4 Guardrail 4)
        non_pool = [k for k in all_keys_sorted if k not in sources_by_subj]
        dummies = rng.sample(non_pool, k=min(num_dummies, len(non_pool))) if num_dummies > 0 else []
        for d in dummies:
            sources_by_subj[d].append("attention_dummy")

        shuffled_keys = list(sources_by_subj.keys())
        rng.shuffle(shuffled_keys)

        pool_by_qid[qid] = {
            "question_id": qid,
            "question": q.question,
            "nuggets_memo": q.nuggets_memo,
            "candidate_keys_shuffled": shuffled_keys,
            "sources_by_subject": {k: sorted(v) for k, v in sources_by_subj.items()},
            "dummy_keys": sorted(dummies),
        }

    return {
        "university_code": catalog.university_code,
        "academic_year": catalog.academic_year,
        "query_count": len(queries),
        "pools": pool_by_qid,
    }


def render_blind_annotation_html(
    pool_manifest: dict[str, Any],
    catalog: SubjectCatalog,
    *,
    title: str = "Phase 3: Cat 1 Blind Relevance Annotation (Anti-Rubber-Stamp UI)",
) -> str:
    """Render standalone HTML with ZERO source tags, ZERO LLM scores/reasons, ZERO dummy markers."""
    card_by_key = {s.subject_key: s for s in catalog.subjects}
    blind_items: list[dict[str, Any]] = []
    for qid, p in pool_manifest["pools"].items():
        candidates = []
        for skey in p["candidate_keys_shuffled"]:
            s = card_by_key.get(skey)
            if not s:
                continue
            # Strictly blind: ONLY syllabus card attributes, NO provenance or dummy flags
            candidates.append(
                {
                    "subject_key": s.subject_key,
                    "name": s.name,
                    "req_type": s.req_type or "",
                    "credits": s.credits,
                    "year_range": s.year_range or "",
                    "group_labels": s.group_labels,
                    "instructors": s.instructors[:4],
                    "description": s.description,
                    "objectives": s.objectives,
                }
            )
        blind_items.append(
            {
                "question_id": qid,
                "question": p["question"],
                "nuggets_memo": p["nuggets_memo"],
                "candidates": candidates,
            }
        )

    items_json = json.dumps(blind_items, ensure_ascii=False)
    return f"""<!DOCTYPE html>
<html lang="ja">
<head>
  <meta charset="UTF-8" />
  <title>{title}</title>
  <style>
    body {{ font-family: system-ui, sans-serif; margin: 24px; max-width: 1120px; background: #f8fafc; color: #0f172a; line-height: 1.5; }}
    .toolbar {{ position: sticky; top: 0; background: #0f172a; color: #fff; padding: 12px 16px; border-radius: 8px; display: flex; justify-content: space-between; align-items: center; margin-bottom: 18px; z-index: 10; }}
    .qbox {{ background: #fff; border: 1px solid #cbd5e1; border-radius: 8px; padding: 16px; margin-bottom: 18px; }}
    .nugget {{ background: #eff6ff; border-left: 4px solid #2563eb; padding: 8px 12px; margin: 8px 0 12px; font-size: 0.92rem; }}
    .cand {{ border: 1px solid #e2e8f0; border-radius: 6px; padding: 12px; margin-bottom: 10px; background: #fff; }}
    .cand-head {{ display: flex; justify-content: space-between; align-items: center; gap: 12px; flex-wrap: wrap; }}
    .meta {{ color: #475569; font-size: 0.85rem; margin: 4px 0; }}
    .desc {{ font-size: 0.9rem; color: #334155; margin-top: 6px; }}
    .btns button {{ border: 1px solid #cbd5e1; background: #f1f5f9; padding: 6px 12px; border-radius: 6px; cursor: pointer; font-weight: 600; margin-left: 4px; }}
    .btns button.active-2 {{ background: #16a34a; color: #fff; border-color: #16a34a; }}
    .btns button.active-1 {{ background: #0284c7; color: #fff; border-color: #0284c7; }}
    .btns button.active-0 {{ background: #64748b; color: #fff; border-color: #64748b; }}
    button.export {{ background: #16a34a; color: #fff; border: none; padding: 8px 16px; border-radius: 6px; cursor: pointer; font-weight: 700; }}
  </style>
</head>
<body>
  <div class="toolbar">
    <div><strong>{title}</strong> | 進捗: <span id="progress">0 / 0</span></div>
    <button class="export" onclick="exportJson()">annotations.json を出力</button>
  </div>
  <div id="root"></div>
  <script>
    const ITEMS = {items_json};
    const STORAGE_KEY = "cat1_blind_annotations_v1";
    let state = JSON.parse(localStorage.getItem(STORAGE_KEY) || "{{}}");

    function setGrade(qid, skey, grade) {{
      state[qid] = state[qid] || {{}};
      state[qid][skey] = grade;
      localStorage.setItem(STORAGE_KEY, JSON.stringify(state));
      updateButtons(qid, skey, grade);
      updateProgress();
    }}

    function updateButtons(qid, skey, grade) {{
      const row = document.getElementById(`row_${{qid}}_${{skey}}`);
      if (!row) return;
      row.querySelectorAll("button").forEach(b => b.className = "");
      const btn = row.querySelector(`button[data-g="${{grade}}"]`);
      if (btn) btn.className = "active-" + grade;
    }}

    function updateProgress() {{
      let total = 0, done = 0;
      ITEMS.forEach(it => it.candidates.forEach(c => {{
        total++;
        if (state[it.question_id] && state[it.question_id][c.subject_key] !== undefined) done++;
      }}));
      document.getElementById("progress").textContent = `${{done}} / ${{total}}`;
    }}

    function render() {{
      const root = document.getElementById("root");
      root.innerHTML = ITEMS.map(it => {{
        const cands = it.candidates.map(c => {{
          const cur = (state[it.question_id] || {{}})[c.subject_key];
          return `
            <div class="cand">
              <div class="cand-head">
                <div><strong>${{c.name}}</strong> <span class="meta">(${{c.year_range}} / ${{c.req_type}} / ${{c.credits ?? '-'}}単位)</span></div>
                <div class="btns" id="row_${{it.question_id}}_${{c.subject_key}}">
                  <button data-g="2" class="${{cur===2?'active-2':''}}" onclick="setGrade('${{it.question_id}}','${{c.subject_key}}',2)">2: 中核</button>
                  <button data-g="1" class="${{cur===1?'active-1':''}}" onclick="setGrade('${{it.question_id}}','${{c.subject_key}}',1)">1: 関連</button>
                  <button data-g="0" class="${{cur===0?'active-0':''}}" onclick="setGrade('${{it.question_id}}','${{c.subject_key}}',0)">0: 無関係</button>
                </div>
              </div>
              <div class="meta">分野: ${{(c.group_labels || []).join(' / ')}} | 担当: ${{(c.instructors || []).join(', ')}}</div>
              <div class="desc"><strong>概要:</strong> ${{c.description || '（記載なし）'}}</div>
              <div class="desc"><strong>到達目標:</strong> ${{c.objectives || '（記載なし）'}}</div>
            </div>
          `;
        }}).join("");
        return `
          <div class="qbox">
            <div><strong>[${{it.question_id}}]</strong> (${{it.candidates.length}} 候補)</div>
            <div style="font-size:1.05rem;margin-top:4px;"><strong>質問:</strong> ${{it.question}}</div>
            <div class="nugget"><strong>評価観点 (Nuggets):</strong> ${{it.nuggets_memo}}</div>
            ${{cands}}
          </div>
        `;
      }}).join("");
      updateProgress();
    }}

    function exportJson() {{
      const blob = new Blob([JSON.stringify(state, null, 2)], {{type: "application/json"}});
      const a = document.createElement("a");
      a.href = URL.createObjectURL(blob);
      a.download = "annotations.json";
      a.click();
    }}
    render();
  </script>
</body>
</html>
"""


def build_hole_filling_pool(
    queries: list[Cat1QuerySpec],
    catalog: SubjectCatalog,
    *,
    judged_by_qid: dict[str, set[str]],
    system_runs: dict[str, dict[str, list[str]]],
    top_k: int = 10,
    num_dummies: int = 1,
    seed: int = 99,
) -> dict[str, Any]:
    """Collect only unjudged Top-K subjects per query for Post-hoc Blind Hole-Filling (Deep Research §3)."""
    rng = random.Random(seed)
    valid_keys = {s.subject_key for s in catalog.subjects}
    all_keys = sorted(valid_keys)
    pools: dict[str, Any] = {}

    for q in queries:
        qid = q.question_id
        judged = judged_by_qid.get(qid, set())
        unjudged: set[str] = set()
        for q_map in system_runs.values():
            for skey in q_map.get(qid, [])[:top_k]:
                if skey in valid_keys and skey not in judged:
                    unjudged.add(skey)
        if not unjudged:
            continue
        pool_keys = list(unjudged)
        non_pool = [k for k in all_keys if k not in unjudged and k not in judged]
        dummies = rng.sample(non_pool, k=min(num_dummies, len(non_pool))) if num_dummies > 0 else []
        pool_keys.extend(dummies)
        rng.shuffle(pool_keys)
        pools[qid] = {
            "question_id": qid,
            "question": q.question,
            "nuggets_memo": q.nuggets_memo,
            "candidate_keys_shuffled": pool_keys,
            "dummy_keys": sorted(dummies),
        }

    return {
        "university_code": catalog.university_code,
        "academic_year": catalog.academic_year,
        "query_count": len(pools),
        "pools": pools,
    }


def _kendall_tau(ranks_a: list[float], ranks_b: list[float]) -> float:
    """Compute Kendall's tau-b between two system score vectors."""
    n = len(ranks_a)
    if n < 2:
        return 1.0
    concordant = 0
    discordant = 0
    ties_a = 0
    ties_b = 0
    for i in range(n):
        for j in range(i + 1, n):
            da = ranks_a[i] - ranks_a[j]
            db = ranks_b[i] - ranks_b[j]
            if da == 0 and db == 0:
                ties_a += 1
                ties_b += 1
            elif da == 0:
                ties_a += 1
            elif db == 0:
                ties_b += 1
            elif da * db > 0:
                concordant += 1
            else:
                discordant += 1
    denom = math.sqrt((concordant + discordant + ties_a) * (concordant + discordant + ties_b))
    return (concordant - discordant) / denom if denom > 0 else 1.0


def run_lou_audit(
    pool_manifest: dict[str, Any],
    gt_grades: dict[str, dict[str, int]],
    system_runs: dict[str, dict[str, list[str]]],
    *,
    k: int = 10,
) -> dict[str, Any]:
    """Leave-One-Out (Zobel 1998) circularity audit across evaluated systems (Deep Research §2)."""
    systems = sorted(system_runs.keys())

    def _mean_ndcg(grades_map: dict[str, dict[str, int]]) -> dict[str, float]:
        out: dict[str, float] = {}
        for sys_name in systems:
            vals: list[float] = []
            for qid, gmap in grades_map.items():
                ranked = system_runs[sys_name].get(qid, [])
                judged_set = set(gmap.keys())
                score = condensed_ndcg_at_k(ranked, gmap, judged_set, k)
                if score is not None:
                    vals.append(score)
            out[sys_name] = sum(vals) / len(vals) if vals else 0.0
        return out

    baseline = _mean_ndcg(gt_grades)
    base_vec = [baseline[s] for s in systems]
    lou_results: dict[str, Any] = {}

    for left_out_sys in systems:
        tag = f"system:{left_out_sys}"
        filtered_grades: dict[str, dict[str, int]] = {}
        removed_unique_relevants = 0
        for qid, gmap in gt_grades.items():
            sources_map = pool_manifest["pools"].get(qid, {}).get("sources_by_subject", {})
            new_g: dict[str, int] = {}
            for skey, rel in gmap.items():
                srcs = sources_map.get(skey, [])
                if rel > 0 and srcs == [tag]:
                    removed_unique_relevants += 1
                    continue
                new_g[skey] = rel
            filtered_grades[qid] = new_g

        after = _mean_ndcg(filtered_grades)
        after_vec = [after[s] for s in systems]
        tau = _kendall_tau(base_vec, after_vec)
        pct_deltas = {
            s: ((after[s] - baseline[s]) / baseline[s] * 100.0) if baseline[s] > 0 else 0.0
            for s in systems
        }
        lou_results[left_out_sys] = {
            "removed_unique_relevants": removed_unique_relevants,
            "scores_after": {s: round(after[s], 4) for s in systems},
            "pct_deltas": {s: round(pct_deltas[s], 2) for s in systems},
            "kendall_tau": round(tau, 4),
        }

    return {
        "k": k,
        "baseline_condensed_ndcg": {s: round(baseline[s], 4) for s in systems},
        "leave_one_out": lou_results,
    }


def main(argv: list[str] | None = None, *, experiment_dir: Path = EXPERIMENT_DIR) -> None:
    parser = argparse.ArgumentParser(description="Cat 1 Multi-System Blind Pooling & Audit CLI.")
    parser.add_argument("--run-id", type=str, default=None, help="Run ID under runs/<run_id>/")
    parser.add_argument("--catalog", type=Path, default=None)
    parser.add_argument("--queries", type=Path, default=None)
    parser.add_argument("--pre-seeds", type=Path, default=None)
    parser.add_argument("--llm-candidates", type=Path, default=None)
    parser.add_argument("--export-2pass-batches", action="store_true")
    parser.add_argument("--build-blind-html", action="store_true")
    parser.add_argument("--finalize-gt", type=Path, default=None, help="Path to annotations.json to finalize gt_final.json")
    parser.add_argument("--promote", action="store_true", help="Promote this run in promoted.json")
    args = parser.parse_args(argv)

    run_dir = init_run_dir(experiment_dir, args.run_id) if args.run_id else None
    out_dir = (run_dir / "outputs") if run_dir else (experiment_dir / "outputs")
    out_dir.mkdir(parents=True, exist_ok=True)

    catalog_path = args.catalog or (
        out_dir / "subject_catalog.json" if (out_dir / "subject_catalog.json").exists() else DEFAULT_CATALOG_PATH
    )
    catalog = (
        SubjectCatalog.model_validate_json(catalog_path.read_text("utf-8"))
        if catalog_path.exists()
        else build_subject_catalog()
    )
    queries_path = args.queries or (out_dir / "queries.json")
    queries = load_and_validate_queries(queries_path) if queries_path.exists() else []

    if args.export_2pass_batches:
        if not queries:
            raise FileNotFoundError(f"queries.json not found: {queries_path}")
        batches = build_2pass_screening_batches(queries, catalog.subjects)
        out_b = out_dir / "screening_batches_2pass.json"
        out_b.write_text(json.dumps(batches, ensure_ascii=False, indent=2), encoding="utf-8")
        if run_dir is not None:
            register_artifact(run_dir, "screening_batches_2pass", out_b, metadata={"batches": len(batches)})
        print(f"Wrote 2-pass batches: {out_b} ({len(batches)} batches)")

    if args.build_blind_html:
        if not queries:
            raise FileNotFoundError(f"queries.json not found: {queries_path}")
        pre_path = args.pre_seeds or (out_dir / "pre_seeds.json")
        pre = json.loads(pre_path.read_text("utf-8")) if pre_path.exists() else {}
        llm_path = args.llm_candidates or (out_dir / "llm_screening_results.json")
        llm_c = json.loads(llm_path.read_text("utf-8")) if llm_path.exists() else {}
        manifest = build_blind_pool(queries, catalog, pre_seeds=pre, llm_candidates=llm_c)
        out_m = out_dir / "pool_manifest.json"
        out_h = out_dir / "cat1_blind_annotation.html"
        out_m.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
        out_h.write_text(render_blind_annotation_html(manifest, catalog), encoding="utf-8")
        if run_dir is not None:
            register_artifact(run_dir, "pool_manifest", out_m)
            register_artifact(run_dir, "blind_annotation_html", out_h)
        print(f"Wrote pool manifest: {out_m} and blind HTML: {out_h}")

    if args.finalize_gt:
        annotations = json.loads(args.finalize_gt.read_text("utf-8"))
        out_gt = out_dir / "gt_final.json"
        gt_payload = {
            "university_code": catalog.university_code,
            "academic_year": catalog.academic_year,
            "judged_grades": annotations,
            "relevant_grades": {
                qid: {k: int(v) for k, v in gmap.items() if int(v) > 0}
                for qid, gmap in annotations.items()
            },
        }
        out_gt.write_text(json.dumps(gt_payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        if run_dir is not None:
            register_artifact(run_dir, "gt_final", out_gt, metadata={"query_count": len(annotations)})
        print(f"Wrote finalized GT: {out_gt}")

    if args.promote:
        if not args.run_id:
            raise ValueError("--promote requires --run-id")
        promoted_path = promote_run(experiment_dir, args.run_id)
        print(f"Promoted run '{args.run_id}': {promoted_path}")


if __name__ == "__main__":
    main()
