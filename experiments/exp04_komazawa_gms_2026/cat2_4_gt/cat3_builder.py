"""Cat 3 (Prerequisite & Sequential Ordering, 25 queries) Builder & Implicit Prerequisite Audit.

Grounded in Deep Research §5 (Trap 1: Implicit Prerequisites) and §6 Phase 1-2:
- Operates on the 153 non-seminar :Subject space (:Subject granularity).
- Grades: REQUIRES_PREREQUISITE=2, RECOMMENDS_PREREQUISITE/COREQUISITE_OR_SERIES=1.
- Emits `cat3_implicit_prereq_audit.html` for primary-syllabus inspection and supports `cat3_overrides.json`.
"""

from __future__ import annotations

import json
from collections import defaultdict
from pathlib import Path
from typing import Any

from experiments.exp04_komazawa_gms_2026.cat1_gt.subject_catalog import SubjectCatalog

_PREREQ_EDGE_TYPES = ("REQUIRES_PREREQUISITE", "RECOMMENDS_PREREQUISITE", "COREQUISITE_OR_SERIES")


def build_cat3_specs(
    catalog: SubjectCatalog,
    graph: dict[str, Any],
    *,
    overrides: dict[str, Any] | None = None,
) -> list[dict[str, Any]]:
    """Build 25 :Subject-level prerequisite/sequential queries from non-seminar graph edges."""
    by_name = {s.name: s for s in catalog.subjects}
    edges = [
        e for e in graph.get("course_edges", [])
        if e.get("edge_type") in _PREREQ_EDGE_TYPES
        and e.get("source_name") in by_name
        and e.get("target_name") in by_name
    ]

    # Group edges by source_name so multi-prereq subjects get all direct prerequisites in GT
    edges_by_src: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for e in edges:
        edges_by_src[e["source_name"]].append(e)

    # Prioritize sources that have REQUIRES_PREREQUISITE or multi-hop chains
    def _src_priority(src_name: str) -> tuple[int, int, str]:
        elist = edges_by_src[src_name]
        has_req = 0 if any(e["edge_type"] == "REQUIRES_PREREQUISITE" for e in elist) else 1
        return (has_req, -len(elist), src_name)

    ordered_sources = sorted(edges_by_src.keys(), key=_src_priority)
    specs: list[dict[str, Any]] = []

    for idx, src_name in enumerate(ordered_sources[:25], start=1):
        src_sub = by_name[src_name]
        elist = edges_by_src[src_name]

        # Collect 1-hop targets and 2-hop transitive targets
        grades: dict[str, int] = {}
        req_keys: list[str] = []
        evidences: list[str] = []

        for e in elist:
            tgt_sub = by_name[e["target_name"]]
            g = 2 if e["edge_type"] == "REQUIRES_PREREQUISITE" else 1
            grades[tgt_sub.subject_key] = max(grades.get(tgt_sub.subject_key, 0), g)
            if e["edge_type"] == "REQUIRES_PREREQUISITE" and tgt_sub.subject_key not in req_keys:
                req_keys.append(tgt_sub.subject_key)
            ev = str(e.get("evidence") or "").strip()
            if ev:
                evidences.append(f"[{e['edge_type']}] {tgt_sub.name}: {ev[:80]}")

            # 2-hop transitive prerequisite
            for e2 in edges_by_src.get(tgt_sub.name, []):
                t2_sub = by_name[e2["target_name"]]
                if t2_sub.subject_key != src_sub.subject_key:
                    grades.setdefault(t2_sub.subject_key, 1)

        qid = f"gms_cat3_{idx:02d}"
        if overrides and qid in overrides:
            ov = overrides[qid]
            for skey in ov.get("remove_subjects", []):
                grades.pop(skey, None)
            for skey, gval in ov.get("add_subjects", {}).items():
                if skey in {s.subject_key for s in catalog.subjects}:
                    grades[skey] = int(gval)

        specs.append(
            {
                "question_id": qid,
                "category": "cat3_prereq",
                "eval_granularity": "subject",
                "anchor_subject_key": src_sub.subject_key,
                "anchor_subject_name": src_sub.name,
                "question": (
                    f"将来「{src_sub.name}」を履修したいと考えています。"
                    "履修要項やシラバス上、事前にまたはセットで履修すべき必須前提・推奨科目と、その根拠を教えてください。"
                ),
                "relevance_subject_grades": grades,
                "required_prereq_subject_keys": req_keys,
                "evidences": evidences,
                "gt_rationale": f"非ゼミ:Subjectエッジに基づく1〜2ホップ前提・シリーズGT（対象={len(grades)}科目）。",
            }
        )

    # If fewer than 25 distinct edge sources exist, supplement with reverse "what does X unlock?" queries
    if len(specs) < 25:
        by_tgt: dict[str, list[dict[str, Any]]] = defaultdict(list)
        for e in edges:
            by_tgt[e["target_name"]].append(e)
        for tgt_name in sorted(by_tgt.keys()):
            if len(specs) >= 25:
                break
            tgt_sub = by_name[tgt_name]
            elist = by_tgt[tgt_name]
            grades = {
                by_name[e["source_name"]].subject_key: (2 if e["edge_type"] == "REQUIRES_PREREQUISITE" else 1)
                for e in elist
            }
            idx = len(specs) + 1
            specs.append(
                {
                    "question_id": f"gms_cat3_{idx:02d}",
                    "category": "cat3_prereq",
                    "eval_granularity": "subject",
                    "anchor_subject_key": tgt_sub.subject_key,
                    "anchor_subject_name": tgt_sub.name,
                    "question": (
                        f"「{tgt_sub.name}」を履修済み（または履修予定）です。"
                        "この科目を前提・推奨またはシリーズとして次に履修できる発展科目を教えてください。"
                    ),
                    "relevance_subject_grades": grades,
                    "required_prereq_subject_keys": [],
                    "evidences": [f"[{e['edge_type']}] {e['source_name']}" for e in elist],
                    "gt_rationale": f"逆方向（発展先）:SubjectエッジGT（対象={len(grades)}科目）。",
                }
            )

    return specs[:25]


def render_cat3_implicit_prereq_audit_html(
    cat3_specs: list[dict[str, Any]],
    catalog: SubjectCatalog,
) -> str:
    """Render interactive Vanilla-JS HTML for auditing & editing Cat 3 GT + exporting `cat3_overrides.json`."""
    by_key = {s.subject_key: s for s in catalog.subjects}
    by_group: dict[str, list[Any]] = defaultdict(list)
    for s in catalog.subjects:
        for gl in s.group_labels:
            by_group[gl].append(s)

    catalog_payload = [
        {
            "subject_key": s.subject_key,
            "name": s.name,
            "req_type": s.req_type or "",
            "year_range": s.year_range or "",
            "group_labels": s.group_labels,
            "description": s.description,
        }
        for s in catalog.subjects
    ]

    specs_payload: list[dict[str, Any]] = []
    for sp in cat3_specs:
        anchor = by_key.get(sp["anchor_subject_key"])
        if not anchor:
            continue
        siblings: list[str] = []
        seen_sib = {anchor.subject_key}
        for gl in anchor.group_labels:
            for sib in by_group.get(gl, []):
                if sib.subject_key not in seen_sib:
                    seen_sib.add(sib.subject_key)
                    siblings.append(sib.subject_key)
        specs_payload.append(
            {
                "question_id": sp["question_id"],
                "question": sp["question"],
                "anchor_subject_key": anchor.subject_key,
                "anchor_name": anchor.name,
                "anchor_description": anchor.description,
                "anchor_objectives": anchor.objectives,
                "initial_grades": sp["relevance_subject_grades"],
                "evidences": sp.get("evidences", []),
                "sibling_keys": siblings,
            }
        )

    catalog_json = json.dumps(catalog_payload, ensure_ascii=False)
    specs_json = json.dumps(specs_payload, ensure_ascii=False)

    return f"""<!DOCTYPE html>
<html lang="ja">
<head>
  <meta charset="UTF-8" />
  <title>Cat 3 Implicit Prerequisite Audit &amp; Override Editor</title>
  <style>
    body {{ font-family: system-ui, sans-serif; margin: 24px; max-width: 1160px; background: #f8fafc; color: #0f172a; line-height: 1.5; }}
    .toolbar {{ position: sticky; top: 0; background: #0f172a; color: #fff; padding: 12px 16px; border-radius: 8px; display: flex; justify-content: space-between; align-items: center; gap: 12px; flex-wrap: wrap; margin-bottom: 18px; z-index: 20; }}
    .toolbar button, .toolbar label.btn {{ background: #0284c7; color: #fff; border: none; padding: 8px 12px; border-radius: 6px; cursor: pointer; font-weight: 600; font-size: 0.88rem; }}
    .toolbar button.export {{ background: #16a34a; }}
    .toolbar button.reset {{ background: #dc2626; }}
    .card {{ background: #fff; border: 1px solid #cbd5e1; border-radius: 8px; padding: 16px; margin-bottom: 18px; }}
    .gt-row {{ display: flex; justify-content: space-between; align-items: center; gap: 10px; padding: 6px 10px; border: 1px solid #e2e8f0; border-radius: 6px; margin-bottom: 6px; background: #f8fafc; }}
    .gt-row.removed {{ opacity: 0.5; text-decoration: line-through; background: #fef2f2; }}
    .badge {{ font-size: 0.75rem; padding: 2px 6px; border-radius: 4px; font-weight: 600; margin-left: 6px; }}
    .b-graph {{ background: #e2e8f0; color: #334155; }}
    .b-add {{ background: #dcfce7; color: #166534; }}
    .b-mod {{ background: #dbeafe; color: #1e40af; }}
    .btns button {{ border: 1px solid #cbd5e1; background: #fff; padding: 4px 8px; border-radius: 4px; cursor: pointer; font-size: 0.8rem; margin-left: 4px; }}
    .btns button.active-2 {{ background: #16a34a; color: #fff; border-color: #16a34a; }}
    .btns button.active-1 {{ background: #0284c7; color: #fff; border-color: #0284c7; }}
    .btns button.del {{ color: #dc2626; border-color: #fecaca; }}
    .search-box {{ width: 100%; padding: 7px 10px; border: 1px solid #cbd5e1; border-radius: 6px; margin: 8px 0; box-sizing: border-box; }}
    .picker-list {{ max-height: 240px; overflow-y: auto; border: 1px solid #e2e8f0; border-radius: 6px; padding: 6px; background: #fafafa; }}
    .cand-item {{ display: flex; justify-content: space-between; align-items: flex-start; gap: 10px; padding: 6px 8px; border-bottom: 1px solid #e2e8f0; font-size: 0.86rem; }}
    .cand-item:last-child {{ border-bottom: none; }}
    .desc-sm {{ color: #475569; font-size: 0.8rem; }}
  </style>
</head>
<body>
  <div class="toolbar">
    <div><strong>Cat 3 一次シラバス暗黙前提監査 ＆ 正解データ編集</strong> | 変更済み設問: <span id="mod-count">0</span> 問</div>
    <div style="display:flex;gap:8px;align-items:center;">
      <label class="btn">JSON 読込<input type="file" accept=".json" style="display:none" onchange="importOverrides(event)" /></label>
      <button class="reset" onclick="resetAll()">変更リセット</button>
      <button class="export" onclick="exportOverrides()">cat3_overrides.json を出力</button>
    </div>
  </div>
  <div id="root"></div>

  <script>
    const CATALOG = {catalog_json};
    const SPECS = {specs_json};
    const BY_KEY = Object.fromEntries(CATALOG.map(s => [s.subject_key, s]));
    const STORAGE_KEY = "cat3_overrides_v1";
    let overrides = JSON.parse(localStorage.getItem(STORAGE_KEY) || "{{}}");

    function saveState() {{
      localStorage.setItem(STORAGE_KEY, JSON.stringify(overrides));
      document.getElementById("mod-count").textContent = Object.keys(overrides).length;
    }}

    function esc(str) {{
      return String(str || "").replace(/[&<>"']/g, m => ({{ "&":"&amp;", "<":"&lt;", ">":"&gt;", '"':"&quot;", "'":"&#39;" }}[m]));
    }}

    function setGrade(qid, skey, grade) {{
      const sp = SPECS.find(x => x.question_id === qid);
      if (!sp) return;
      const initG = sp.initial_grades[skey];
      const ov = overrides[qid] || {{ add_subjects: {{}}, remove_subjects: [] }};
      ov.remove_subjects = (ov.remove_subjects || []).filter(k => k !== skey);
      if (initG === grade) {{
        delete (ov.add_subjects || {{}})[skey];
      }} else {{
        ov.add_subjects = ov.add_subjects || {{}};
        ov.add_subjects[skey] = grade;
      }}
      cleanupOverride(qid, ov);
      updateGtSection(qid);
      syncPickerButtons(qid);
    }}

    function removeSubject(qid, skey) {{
      const sp = SPECS.find(x => x.question_id === qid);
      if (!sp) return;
      const ov = overrides[qid] || {{ add_subjects: {{}}, remove_subjects: [] }};
      if (ov.add_subjects) delete ov.add_subjects[skey];
      if (sp.initial_grades[skey] !== undefined) {{
        ov.remove_subjects = ov.remove_subjects || [];
        if (!ov.remove_subjects.includes(skey)) ov.remove_subjects.push(skey);
      }}
      cleanupOverride(qid, ov);
      updateGtSection(qid);
      syncPickerButtons(qid);
    }}

    function restoreSubject(qid, skey) {{
      const ov = overrides[qid];
      if (!ov) return;
      ov.remove_subjects = (ov.remove_subjects || []).filter(k => k !== skey);
      cleanupOverride(qid, ov);
      updateGtSection(qid);
      syncPickerButtons(qid);
    }}

    function cleanupOverride(qid, ov) {{
      const hasAdd = ov.add_subjects && Object.keys(ov.add_subjects).length > 0;
      const hasRem = ov.remove_subjects && ov.remove_subjects.length > 0;
      if (!hasAdd && !hasRem) {{
        delete overrides[qid];
      }} else {{
        const clean = {{}};
        if (hasAdd) clean.add_subjects = ov.add_subjects;
        if (hasRem) clean.remove_subjects = ov.remove_subjects;
        overrides[qid] = clean;
      }}
      saveState();
    }}

    function effectiveGrades(sp) {{
      const ov = overrides[sp.question_id] || {{}};
      const res = {{ ...sp.initial_grades }};
      for (const k of (ov.remove_subjects || [])) delete res[k];
      for (const [k, v] of Object.entries(ov.add_subjects || {{}})) res[k] = v;
      return res;
    }}

    function renderPickerRows(qid, queryText) {{
      const sp = SPECS.find(x => x.question_id === qid);
      const eff = effectiveGrades(sp);
      const kw = (queryText || "").trim().toLowerCase();
      const hits = CATALOG.filter(s => {{
        if (s.subject_key === sp.anchor_subject_key) return false;
        if (!kw) return true;
        const hay = (s.name + " " + (s.group_labels || []).join(" ") + " " + s.description).toLowerCase();
        return hay.includes(kw);
      }}).slice(0, 40);

      if (!hits.length) return "<div class='desc-sm' style='padding:6px;'>該当科目なし</div>";
      return hits.map(s => {{
        const cur = eff[s.subject_key];
        return `
        <div class="cand-item" data-pick-key="${{esc(s.subject_key)}}">
          <div>
            <strong>${{esc(s.name)}}</strong> <span class="desc-sm">(${{esc(s.year_range)}} / ${{esc((s.group_labels || []).join(', '))}})</span>
            <div class="desc-sm">${{esc(s.description.slice(0, 140))}}</div>
          </div>
          <div class="btns" style="white-space:nowrap;">
            <button data-g="2" class="${{cur===2?'active-2':''}}" onclick="setGrade('${{qid}}','${{s.subject_key}}',2)">+ Grade 2</button>
            <button data-g="1" class="${{cur===1?'active-1':''}}" onclick="setGrade('${{qid}}','${{s.subject_key}}',1)">+ Grade 1</button>
          </div>
        </div>
      `;
      }}).join("");
    }}

    function filterCatalog(qid, val) {{
      const box = document.getElementById(`picker_${{qid}}`);
      if (box) box.innerHTML = renderPickerRows(qid, val);
    }}

    function syncPickerButtons(qid) {{
      const sp = SPECS.find(x => x.question_id === qid);
      const card = document.getElementById(`card_${{qid}}`);
      if (!sp || !card) return;
      const eff = effectiveGrades(sp);
      card.querySelectorAll("[data-pick-key]").forEach(row => {{
        const skey = row.getAttribute("data-pick-key");
        const cur = eff[skey];
        const b2 = row.querySelector('button[data-g="2"]');
        const b1 = row.querySelector('button[data-g="1"]');
        if (b2) b2.className = cur === 2 ? "active-2" : "";
        if (b1) b1.className = cur === 1 ? "active-1" : "";
      }});
    }}

    function updateGtSection(qid) {{
      const sp = SPECS.find(x => x.question_id === qid);
      const sec = document.getElementById(`gt_section_${{qid}}`);
      if (!sp || !sec) return;
      const ov = overrides[qid] || {{}};
      const eff = effectiveGrades(sp);
      const removed = ov.remove_subjects || [];

      const gtRows = Object.entries(eff)
        .sort((a, b) => (b[1] - a[1]) || a[0].localeCompare(b[0]))
        .map(([k, g]) => {{
          const s = BY_KEY[k] || {{ name: k, year_range: "" }};
          const isNew = sp.initial_grades[k] === undefined;
          const isMod = !isNew && sp.initial_grades[k] !== g;
          const badge = isNew ? "<span class='badge b-add'>手動追加</span>" : isMod ? "<span class='badge b-mod'>変更</span>" : "<span class='badge b-graph'>Graph由来</span>";
          return `
            <div class="gt-row">
              <div><strong>[Grade ${{g}}]</strong> ${{esc(s.name)}} ${{badge}} <span class="desc-sm">(<code>${{esc(k)}}</code>)</span></div>
              <div class="btns">
                <button class="${{g===2?'active-2':''}}" onclick="setGrade('${{qid}}','${{k}}',2)">2: 必須前提</button>
                <button class="${{g===1?'active-1':''}}" onclick="setGrade('${{qid}}','${{k}}',1)">1: 推奨・シリーズ</button>
                <button class="del" onclick="removeSubject('${{qid}}','${{k}}')">削除</button>
              </div>
            </div>
          `;
        }}).join("");

      const remRows = removed.map(k => {{
        const s = BY_KEY[k] || {{ name: k }};
        return `
          <div class="gt-row removed">
            <div>${{esc(s.name)}} (<code>${{esc(k)}}</code>)</div>
            <div class="btns"><button onclick="restoreSubject('${{qid}}','${{k}}')">復元</button></div>
          </div>
        `;
      }}).join("");

      sec.innerHTML = `
        <div><strong>確定 GT (${{Object.keys(eff).length}}件):</strong></div>
        <div style="margin:6px 0 10px;">${{gtRows}}${{remRows}}</div>
      `;
    }}

    function renderCard(qid) {{
      const sp = SPECS.find(x => x.question_id === qid);
      const container = document.getElementById(`card_${{qid}}`);
      if (!sp || !container) return;
      const eff = effectiveGrades(sp);

      const sibRows = sp.sibling_keys.map(k => {{
        const s = BY_KEY[k];
        if (!s) return "";
        const cur = eff[k];
        return `
          <div class="cand-item" data-pick-key="${{esc(k)}}">
            <div>
              <strong>${{esc(s.name)}}</strong> <span class="desc-sm">(${{esc(s.year_range)}})</span>
              <div class="desc-sm">${{esc(s.description.slice(0, 160))}}</div>
            </div>
            <div class="btns" style="white-space:nowrap;">
              <button data-g="2" class="${{cur===2?'active-2':''}}" onclick="setGrade('${{qid}}','${{k}}',2)">+ Grade 2</button>
              <button data-g="1" class="${{cur===1?'active-1':''}}" onclick="setGrade('${{qid}}','${{k}}',1)">+ Grade 1</button>
            </div>
          </div>
        `;
      }}).join("") || "<div class='desc-sm' style='padding:6px;'>同グループ周辺科目はありません</div>";

      const evRows = (sp.evidences || []).map(e => `<li>${{esc(e)}}</li>`).join("");

      container.innerHTML = `
        <h3>[${{esc(qid)}}] ${{esc(sp.anchor_name)}}</h3>
        <p><strong>質問:</strong> ${{esc(sp.question)}}</p>
        <p class="desc-sm"><strong>アンカー概要:</strong> ${{esc(sp.anchor_description)}}</p>
        <p class="desc-sm"><strong>到達目標:</strong> ${{esc(sp.anchor_objectives)}}</p>
        <div id="gt_section_${{qid}}"></div>
        <details><summary>エッジ一次根拠 (${{(sp.evidences || []).length}}件)</summary><ul>${{evRows}}</ul></details>
        <details style="margin-top:8px;"><summary>同グループ周辺科目から追加（暗黙前提候補: ${{sp.sibling_keys.length}}件）</summary>
          <div class="picker-list">${{sibRows}}</div>
        </details>
        <details style="margin-top:8px;"><summary>全 153 非ゼミ科目から検索して追加</summary>
          <input class="search-box" placeholder="科目名・分野・概要で検索..." oninput="filterCatalog('${{qid}}', this.value)" />
          <div class="picker-list" id="picker_${{qid}}">${{renderPickerRows(qid, "")}}</div>
        </details>
      `;
      updateGtSection(qid);
    }}

    function renderAll() {{
      document.getElementById("root").innerHTML = SPECS.map(sp => `<div class="card" id="card_${{sp.question_id}}"></div>`).join("");
      SPECS.forEach(sp => renderCard(sp.question_id));
      saveState();
    }}

    function exportOverrides() {{
      const blob = new Blob([JSON.stringify(overrides, null, 2)], {{ type: "application/json" }});
      const a = document.createElement("a");
      a.href = URL.createObjectURL(blob);
      a.download = "cat3_overrides.json";
      a.click();
    }}

    function importOverrides(event) {{
      const file = event.target.files[0];
      if (!file) return;
      file.text().then(txt => {{
        overrides = JSON.parse(txt);
        saveState();
        renderAll();
      }});
    }}

    function resetAll() {{
      if (!confirm("すべての変更をリセットしますか？")) return;
      overrides = {{}};
      saveState();
      renderAll();
    }}

    renderAll();
  </script>
</body>
</html>
"""
