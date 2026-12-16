"""Cross-Family Query Pack validation & Pre-Pooling Human Intuition Seeding HTML generator.

Grounded in Deep Research §2, §4 (Guardrail 2), and §6 Phase 0 & Phase 2-1:
- Validates externally generated queries (from a non-Gemini model with zero syllabus leakage).
- Generates `cat1_pre_seeding.html` so human experts record 2-5 core subjects BEFORE seeing any pool.
"""

from __future__ import annotations

import argparse
import html
import json
import re
from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field

from eval.experiments.komazawa_gms_2026.cat1_gt.subject_catalog import (
    DEFAULT_OUTPUT_PATH as DEFAULT_CATALOG_PATH,
    EXPERIMENT_DIR,
    SubjectCatalog,
    build_subject_catalog,
)
from eval.experiments.komazawa_gms_2026.run_lineage import init_run_dir, register_artifact

DEFAULT_PROMPT_PATH = EXPERIMENT_DIR / "prompts" / "query_gen_cross_family.md"
DEFAULT_QUERIES_PATH = EXPERIMENT_DIR / "outputs" / "queries.json"
DEFAULT_PRE_SEED_HTML = EXPERIMENT_DIR / "outputs" / "cat1_pre_seeding.html"


class Cat1QuerySpec(BaseModel):
    question_id: str
    topic_area: str = ""
    student_persona: str = ""
    question: str
    paraphrases: list[str] = Field(default_factory=list)
    nuggets_memo: str = ""


def load_and_validate_queries(queries_path: Path) -> list[Cat1QuerySpec]:
    raw = json.loads(queries_path.read_text("utf-8"))
    if not isinstance(raw, list) or not raw:
        raise ValueError("queries.json must be a non-empty JSON list.")
    specs = [Cat1QuerySpec.model_validate(item) for item in raw]
    seen_ids: set[str] = set()
    for s in specs:
        if not s.question.strip():
            raise ValueError(f"Empty question in {s.question_id}")
        if s.question_id in seen_ids:
            raise ValueError(f"Duplicate question_id: {s.question_id}")
        seen_ids.add(s.question_id)
    return specs


def check_prompt_zero_leakage(prompt_text: str, catalog: SubjectCatalog) -> list[str]:
    """Verify the cross-family query generation prompt leaks no concrete syllabus titles or IDs."""
    leaked: list[str] = []
    # Extract the actual prompt body inside the fenced block if present
    m = re.search(r"```text\s*(.*?)\s*```", prompt_text, flags=re.DOTALL)
    body = m.group(1) if m else prompt_text
    for sub in catalog.subjects:
        if len(sub.name) >= 4 and sub.name in body:
            leaked.append(sub.name)
        for sid in sub.syllabus_ids:
            if sid in body:
                leaked.append(sid)
    return leaked


def build_pre_seeding_html(queries: list[Cat1QuerySpec], catalog: SubjectCatalog) -> str:
    """Build grouped 153-:Subject card HTML for Pre-Pooling Seeding with zero scroll/collapse reset."""
    q_json = json.dumps([q.model_dump() for q in queries], ensure_ascii=False)
    s_json = json.dumps(
        [
            {
                "subject_key": s.subject_key,
                "name": s.name,
                "req_type": s.req_type or "",
                "credits": s.credits,
                "year_range": s.year_range or "",
                "group_labels": s.group_labels or ["その他"],
                "description": s.description,
                "objectives": s.objectives,
            }
            for s in catalog.subjects
        ],
        ensure_ascii=False,
    )
    return f"""<!DOCTYPE html>
<html lang="ja">
<head>
  <meta charset="UTF-8" />
  <title>Cat 1 Pre-Pooling Human Intuition Seeding (Grouped 153-Subject Cards)</title>
  <style>
    body {{ font-family: system-ui, sans-serif; margin: 24px; max-width: 1180px; background: #f8fafc; color: #0f172a; line-height: 1.5; }}
    .toolbar {{ position: sticky; top: 0; background: #0f172a; color: #fff; padding: 12px 16px; border-radius: 8px; display: flex; justify-content: space-between; align-items: center; gap: 10px; flex-wrap: wrap; margin-bottom: 18px; z-index: 20; }}
    .toolbar button, .toolbar label.btn {{ background: #0284c7; color: #fff; border: none; padding: 8px 12px; border-radius: 6px; cursor: pointer; font-weight: 600; font-size: 0.88rem; }}
    .toolbar button.export {{ background: #16a34a; }}
    .toolbar button.reset {{ background: #dc2626; }}
    .qcard {{ border: 1px solid #cbd5e1; border-radius: 8px; padding: 16px; margin-bottom: 20px; background: #fff; }}
    .meta {{ color: #475569; font-size: 0.9rem; margin-bottom: 6px; }}
    .nugget {{ background: #eff6ff; border-left: 4px solid #2563eb; padding: 8px 12px; margin: 8px 0; font-size: 0.92rem; }}
    .chips {{ display: flex; flex-wrap: wrap; gap: 6px; margin: 8px 0 10px; min-height: 28px; }}
    .chip {{ background: #dcfce7; color: #166534; border: 1px solid #86efac; border-radius: 999px; padding: 2px 10px; font-size: 0.82rem; font-weight: 600; display: inline-flex; align-items: center; gap: 6px; }}
    .chip button {{ background: none; border: none; color: #166534; cursor: pointer; font-weight: 700; padding: 0; font-size: 0.9rem; }}
    .controls {{ display: flex; gap: 8px; align-items: center; margin: 8px 0; flex-wrap: wrap; }}
    input.filter {{ flex: 1; min-width: 240px; padding: 7px 10px; border: 1px solid #cbd5e1; border-radius: 6px; }}
    .ctrl-btn {{ background: #f1f5f9; color: #334155; border: 1px solid #cbd5e1; padding: 6px 10px; border-radius: 6px; cursor: pointer; font-size: 0.82rem; font-weight: 600; }}
    .grp-box {{ border: 1px solid #e2e8f0; border-radius: 6px; margin-bottom: 8px; padding: 6px 10px; background: #fafafa; }}
    .grp-box summary {{ cursor: pointer; font-weight: 700; font-size: 0.9rem; color: #1e293b; padding: 4px 0; }}
    .subj-grid {{ display: grid; grid-template-columns: repeat(auto-fill, minmax(330px, 1fr)); gap: 8px; margin-top: 8px; }}
    .scard {{ border: 1px solid #e2e8f0; border-radius: 6px; padding: 10px; background: #fff; display: flex; flex-direction: column; justify-content: space-between; gap: 6px; }}
    .scard.selected {{ border-color: #16a34a; background: #f0fdf4; }}
    .s-meta {{ font-size: 0.78rem; color: #475569; }}
    .s-desc {{ font-size: 0.82rem; color: #334155; }}
    .add-btn {{ border: 1px solid #cbd5e1; background: #f1f5f9; color: #0f172a; padding: 5px 10px; border-radius: 6px; cursor: pointer; font-weight: 600; font-size: 0.82rem; align-self: flex-end; }}
    .add-btn.active {{ background: #16a34a; color: #fff; border-color: #16a34a; }}
  </style>
</head>
<body>
  <div class="toolbar">
    <div><strong>Phase 2-1: Pre-Pooling Human Intuition Seeding</strong>（検索結果を見る前に分野カードから中核科目を連続登録）</div>
    <div style="display:flex;gap:8px;align-items:center;">
      <label class="btn">JSON 読込<input type="file" accept=".json" style="display:none" onchange="importSeeds(event)" /></label>
      <button class="reset" onclick="resetSeeds()">リセット</button>
      <button class="export" onclick="exportSeeds()">pre_seeds.json を出力</button>
    </div>
  </div>
  <div id="root"></div>
  <script>
    const QUERIES = {q_json};
    const SUBJECTS = {s_json};
    const BY_KEY = Object.fromEntries(SUBJECTS.map(s => [s.subject_key, s]));
    const STORAGE_KEY = "cat1_pre_seeds_v1";
    let seeds = JSON.parse(localStorage.getItem(STORAGE_KEY) || "{{}}");

    function esc(str) {{
      return String(str || "").replace(/[&<>"']/g, m => ({{ "&":"&amp;", "<":"&lt;", ">":"&gt;", '"':"&quot;", "'":"&#39;" }}[m]));
    }}

    // Group subjects by primary CourseGroup label
    const GROUPS_ORDER = [];
    const SUBJECTS_BY_GROUP = {{}};
    SUBJECTS.forEach(s => {{
      const gl = (s.group_labels && s.group_labels[0]) || "その他";
      if (!SUBJECTS_BY_GROUP[gl]) {{
        SUBJECTS_BY_GROUP[gl] = [];
        GROUPS_ORDER.push(gl);
      }}
      SUBJECTS_BY_GROUP[gl].push(s);
    }});

    function toggleSubject(qid, skey) {{
      seeds[qid] = seeds[qid] || [];
      const idx = seeds[qid].indexOf(skey);
      const added = idx === -1;
      if (added) seeds[qid].push(skey);
      else seeds[qid].splice(idx, 1);
      if (seeds[qid].length === 0) delete seeds[qid];
      localStorage.setItem(STORAGE_KEY, JSON.stringify(seeds));

      // Update ONLY chips, counter, and card button state in-place (preserves <details> & scroll!)
      updateSelectedBar(qid);
      const qEl = document.querySelector(`.qcard[data-qid="${{qid}}"]`);
      if (qEl) {{
        qEl.querySelectorAll(`.scard[data-skey="${{CSS.escape(skey)}}"]`).forEach(card => {{
          card.classList.toggle("selected", added);
          const btn = card.querySelector("button.add-btn");
          if (btn) {{
            btn.classList.toggle("active", added);
            btn.textContent = added ? "選択中 ✓" : "+ シードに追加";
          }}
        }});
      }}
    }}

    function updateSelectedBar(qid) {{
      const chosen = seeds[qid] || [];
      const cnt = document.getElementById("cnt_" + qid);
      if (cnt) cnt.textContent = chosen.length;
      const bar = document.getElementById("chips_" + qid);
      if (!bar) return;
      if (!chosen.length) {{
        bar.innerHTML = "<span class='s-meta'>未選択（下の分野グループを開いて連続クリックで追加できます）</span>";
        return;
      }}
      bar.innerHTML = chosen.map(k => {{
        const s = BY_KEY[k] || {{ name: k }};
        return `<span class="chip">${{esc(s.name)}} <button title="削除" onclick="toggleSubject('${{qid}}','${{k}}')">×</button></span>`;
      }}).join("");
    }}

    function filterCards(qid, kw) {{
      const q = (kw || "").trim().toLowerCase();
      const qEl = document.querySelector(`.qcard[data-qid="${{qid}}"]`);
      if (!qEl) return;
      qEl.querySelectorAll("details.grp-box").forEach(det => {{
        let visibleInGrp = 0;
        det.querySelectorAll(".scard").forEach(card => {{
          const hit = !q || card.dataset.search.includes(q);
          card.style.display = hit ? "flex" : "none";
          if (hit) visibleInGrp++;
        }});
        det.style.display = visibleInGrp > 0 ? "block" : "none";
        if (q && visibleInGrp > 0) det.open = true;
      }});
    }}

    function setAllGroups(qid, openState) {{
      const qEl = document.querySelector(`.qcard[data-qid="${{qid}}"]`);
      if (qEl) qEl.querySelectorAll("details.grp-box").forEach(d => {{ d.open = openState; }});
    }}

    function render() {{
      const root = document.getElementById("root");
      root.innerHTML = QUERIES.map(q => {{
        const chosen = new Set(seeds[q.question_id] || []);
        const grpHtml = GROUPS_ORDER.map(gl => {{
          const list = SUBJECTS_BY_GROUP[gl];
          const cards = list.map(s => {{
            const isSel = chosen.has(s.subject_key);
            const searchHay = (s.name + " " + gl + " " + s.description + " " + s.objectives).toLowerCase();
            return `
              <div class="scard ${{isSel ? 'selected' : ''}}" data-skey="${{esc(s.subject_key)}}" data-search="${{esc(searchHay)}}">
                <div>
                  <div><strong>${{esc(s.name)}}</strong></div>
                  <div class="s-meta">${{esc(s.year_range)}} / ${{esc(s.req_type)}} / ${{s.credits ?? '-'}}単位</div>
                  <div class="s-desc">${{esc((s.description || '').slice(0, 130))}}</div>
                </div>
                <button class="add-btn ${{isSel ? 'active' : ''}}" onclick="toggleSubject('${{q.question_id}}','${{s.subject_key}}')">${{isSel ? '選択中 ✓' : '+ シードに追加'}}</button>
              </div>
            `;
          }}).join("");
          return `
            <details class="grp-box">
              <summary>${{esc(gl)}} (${{list.length}}科目)</summary>
              <div class="subj-grid">${{cards}}</div>
            </details>
          `;
        }}).join("");

        return `
          <div class="qcard" data-qid="${{esc(q.question_id)}}">
            <div class="meta"><strong>${{esc(q.question_id)}}</strong> | ${{esc(q.topic_area)}} | 選択数: <strong id="cnt_${{esc(q.question_id)}}">${{chosen.size}}</strong> 件</div>
            <div style="font-size:1.03rem;"><strong>質問:</strong> ${{esc(q.question)}}</div>
            <div class="nugget"><strong>Nuggets:</strong> ${{esc(q.nuggets_memo)}}</div>
            <div class="chips" id="chips_${{esc(q.question_id)}}"></div>
            <div class="controls">
              <input class="filter" placeholder="科目名・分野・シラバス概要で絞り込み..." oninput="filterCards('${{q.question_id}}', this.value)" />
              <button class="ctrl-btn" onclick="setAllGroups('${{q.question_id}}', true)">全グループ展開</button>
              <button class="ctrl-btn" onclick="setAllGroups('${{q.question_id}}', false)">全グループ閉じる</button>
            </div>
            ${{grpHtml}}
          </div>
        `;
      }}).join("");
      QUERIES.forEach(q => updateSelectedBar(q.question_id));
    }}

    function exportSeeds() {{
      const blob = new Blob([JSON.stringify(seeds, null, 2)], {{type: "application/json"}});
      const a = document.createElement("a");
      a.href = URL.createObjectURL(blob);
      a.download = "pre_seeds.json";
      a.click();
    }}

    function importSeeds(event) {{
      const file = event.target.files[0];
      if (!file) return;
      file.text().then(txt => {{
        seeds = JSON.parse(txt);
        localStorage.setItem(STORAGE_KEY, JSON.stringify(seeds));
        render();
      }});
    }}

    function resetSeeds() {{
      if (!confirm("事前シード選択をすべてリセットしますか？")) return;
      seeds = {{}};
      localStorage.setItem(STORAGE_KEY, JSON.stringify(seeds));
      render();
    }}
    render();
  </script>
</body>
</html>
"""


def main(argv: list[str] | None = None, *, experiment_dir: Path = EXPERIMENT_DIR) -> None:
    parser = argparse.ArgumentParser(description="Validate Cat 1 queries & generate Pre-Seeding HTML.")
    parser.add_argument("--run-id", type=str, default=None, help="Run ID under runs/<run_id>/")
    parser.add_argument("--catalog", type=Path, default=None)
    parser.add_argument("--prompt", type=Path, default=DEFAULT_PROMPT_PATH)
    parser.add_argument("--validate", type=Path, default=None, help="Path to queries.json to validate")
    parser.add_argument("--build-pre-seed-html", action="store_true")
    parser.add_argument("--out-html", type=Path, default=None)
    args = parser.parse_args(argv)

    run_dir = init_run_dir(experiment_dir, args.run_id) if args.run_id else None
    catalog_path = args.catalog or (
        run_dir / "outputs" / "subject_catalog.json"
        if run_dir and (run_dir / "outputs" / "subject_catalog.json").exists()
        else DEFAULT_CATALOG_PATH
    )
    catalog = (
        SubjectCatalog.model_validate_json(catalog_path.read_text("utf-8"))
        if catalog_path.exists()
        else build_subject_catalog()
    )
    if args.prompt.exists():
        leaks = check_prompt_zero_leakage(args.prompt.read_text("utf-8"), catalog)
        if leaks:
            raise ValueError(f"Zero-leakage check failed for {args.prompt}: {leaks}")
        print(f"Zero-leakage check passed: {args.prompt}")

    queries_path = args.validate or (
        run_dir / "outputs" / "queries.json"
        if run_dir and (run_dir / "outputs" / "queries.json").exists()
        else None
    )
    if queries_path:
        queries = load_and_validate_queries(queries_path)
        print(f"Validated {len(queries)} Cat 1 queries from {queries_path}")
        if run_dir is not None:
            register_artifact(run_dir, "queries", queries_path, metadata={"query_count": len(queries)})
        if args.build_pre_seed_html:
            out_html = args.out_html or (
                run_dir / "outputs" / "cat1_pre_seeding.html" if run_dir else DEFAULT_PRE_SEED_HTML
            )
            out_html.parent.mkdir(parents=True, exist_ok=True)
            out_html.write_text(build_pre_seeding_html(queries, catalog), encoding="utf-8")
            if run_dir is not None:
                register_artifact(run_dir, "pre_seeding_html", out_html)
            print(f"Wrote Pre-Seeding HTML: {out_html}")


if __name__ == "__main__":
    main()
