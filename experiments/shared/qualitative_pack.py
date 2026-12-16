"""実験 B: 配布可能なスタンドアロン HTML/ZIP 定性アンケートキット生成 ＆ 複数人 JSON 集計。"""

from __future__ import annotations

import argparse
import hashlib
import json
import random
import statistics
import zipfile
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

from experiments.shared.paths import EXPERIMENTS_ROOT

KANSAI_RESULTS_DIR = EXPERIMENTS_ROOT / "exp03_kansai_2026" / "results"
DEFAULT_RUNS_JSONL = KANSAI_RESULTS_DIR / "exp_a_agent_runs.jsonl"
DEFAULT_KIT_DIR = KANSAI_RESULTS_DIR / "exp_b_survey_kit"
DEFAULT_ZIP_PATH = KANSAI_RESULTS_DIR / "exp_b_survey_kit.zip"
DEFAULT_KEY_PATH = KANSAI_RESULTS_DIR / "exp_b_internal" / "blind_key.json"
DEFAULT_SUMMARY_MD = KANSAI_RESULTS_DIR / "exp_b_summary.md"
DEFAULT_SUMMARY_JSON = KANSAI_RESULTS_DIR / "exp_b_summary.json"
BLIND_LABELS = ("Method A", "Method B", "Method C", "Method D")

_README_TEXT = """\
======================================================================
履修ナビゲーター 定性評価アンケート（実験 B）実施手順書
======================================================================

1. この ZIP ファイルを任意のフォルダに展開（解凍）してください。
2. 展開したフォルダ内の「index.html」をブラウザ（Chrome / Edge / Safari 等）
   でダブルクリックして開いてください。（インターネット接続不要で動作します）
3. 画面上部に「評価者 ID（お名前やイニシャル等）」を入力してください。
   回答途中の内容はブラウザ内に自動保存されます。
4. 各質問について 4 つの匿名化された回答（Method A〜D）を読み比べ、
   - 各回答の納得度スコア（1〜5）
   - 総合ランキング（1位〜4位）
   - 決定理由タグ・自由コメント（任意）
   を選択してください。
5. 完了（または一時保存）時に画面上部/下部の
   「回答データを JSON でダウンロード」ボタンを押して
   `.json` ファイルを保存し、その JSON ファイルのみをご返送ください。
======================================================================
"""

_HTML_TEMPLATE = """<!DOCTYPE html>
<html lang="ja">
<head>
<meta charset="UTF-8" />
<meta name="viewport" content="width=device-width, initial-scale=1.0" />
<title>履修AI 回答品質アンケート（実験 B）</title>
<style>
  :root {
    --bg: #f5f7fb; --card: #ffffff; --ink: #1e293b; --muted: #64748b;
    --border: #dbe2ea; --accent: #2563eb; --accent-soft: #eff6ff;
    --ok: #16a34a; --warn: #d97706;
  }
  * { box-sizing: border-box; }
  body { margin: 0; font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", "Hiragino Kaku Gothic ProN", "Yu Gothic", sans-serif; background: var(--bg); color: var(--ink); line-height: 1.6; }
  header { position: sticky; top: 0; z-index: 20; background: #0f172a; color: #fff; padding: 12px 20px; display: flex; flex-wrap: wrap; gap: 12px; align-items: center; justify-content: space-between; box-shadow: 0 2px 8px rgba(0,0,0,0.15); }
  header h1 { font-size: 16px; margin: 0; }
  .toolbar { display: flex; flex-wrap: wrap; gap: 10px; align-items: center; }
  .toolbar input, .toolbar select { padding: 6px 10px; border-radius: 6px; border: 1px solid #475569; background: #1e293b; color: #fff; font-size: 13px; }
  .btn { cursor: pointer; border: none; border-radius: 6px; padding: 8px 14px; font-size: 13px; font-weight: 600; transition: opacity 0.15s; }
  .btn:hover { opacity: 0.9; }
  .btn-primary { background: var(--accent); color: #fff; }
  .btn-success { background: var(--ok); color: #fff; }
  .btn-ghost { background: #334155; color: #fff; }
  .btn-light { background: #e2e8f0; color: var(--ink); }
  main { max-width: 1320px; margin: 20px auto; padding: 0 16px 60px; }
  .status-bar { background: var(--card); border: 1px solid var(--border); border-radius: 10px; padding: 14px 18px; margin-bottom: 18px; display: flex; flex-wrap: wrap; gap: 14px; align-items: center; justify-content: space-between; }
  .progress-wrap { flex: 1; min-width: 240px; }
  .progress-track { height: 10px; background: #e2e8f0; border-radius: 999px; overflow: hidden; margin-top: 4px; }
  .progress-fill { height: 100%; background: var(--ok); width: 0%; transition: width 0.2s; }
  .q-nav { display: flex; gap: 6px; flex-wrap: wrap; margin-bottom: 16px; max-height: 112px; overflow-y: auto; padding: 8px; background: var(--card); border: 1px solid var(--border); border-radius: 10px; }
  .q-pill { border: 1px solid var(--border); background: #fff; border-radius: 6px; padding: 4px 8px; font-size: 12px; cursor: pointer; }
  .q-pill.active { background: var(--accent); color: #fff; border-color: var(--accent); font-weight: 700; }
  .q-pill.done { background: #dcfce7; border-color: #86efac; color: #166534; }
  .q-pill.active.done { background: var(--ok); color: #fff; }
  .question-card { background: var(--card); border: 1px solid var(--border); border-radius: 10px; padding: 18px; margin-bottom: 18px; }
  .cat-badge { display: inline-block; padding: 2px 8px; border-radius: 999px; background: var(--accent-soft); color: var(--accent); font-size: 12px; font-weight: 600; }
  .q-text { font-size: 18px; font-weight: 700; margin: 8px 0 4px; }
  .grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(290px, 1fr)); gap: 14px; margin-bottom: 18px; }
  .cand-card { background: var(--card); border: 2px solid var(--border); border-radius: 10px; padding: 14px; display: flex; flex-direction: column; gap: 10px; }
  .cand-card.rank-1 { border-color: #2563eb; box-shadow: 0 0 0 2px rgba(37,99,235,0.12); }
  .cand-head { display: flex; justify-content: space-between; align-items: center; border-bottom: 1px solid var(--border); padding-bottom: 8px; }
  .cand-label { font-weight: 700; font-size: 15px; }
  .cand-body { font-size: 13.5px; white-space: pre-wrap; max-height: 360px; overflow-y: auto; background: #f8fafc; padding: 10px; border-radius: 6px; border: 1px solid #e2e8f0; }
  .cited-box { font-size: 12px; color: var(--muted); }
  .cited-tag { display: inline-block; background: #e2e8f0; color: #334155; padding: 1px 6px; border-radius: 4px; margin: 2px 3px 2px 0; }
  .rate-row { display: flex; align-items: center; justify-content: space-between; gap: 8px; flex-wrap: wrap; border-top: 1px solid var(--border); padding-top: 8px; }
  .likert { display: flex; gap: 4px; }
  .likert button { border: 1px solid var(--border); background: #fff; border-radius: 5px; width: 30px; height: 28px; cursor: pointer; font-weight: 600; font-size: 12px; }
  .likert button.selected { background: var(--accent); color: #fff; border-color: var(--accent); }
  .rank-select { padding: 4px 8px; border-radius: 5px; border: 1px solid var(--border); font-size: 12.5px; }
  .eval-panel { background: var(--card); border: 1px solid var(--border); border-radius: 10px; padding: 16px; display: flex; flex-direction: column; gap: 12px; }
  .tags-row { display: flex; flex-wrap: wrap; gap: 10px; font-size: 13px; }
  .tags-row label { display: flex; align-items: center; gap: 5px; background: #f8fafc; padding: 5px 10px; border-radius: 6px; border: 1px solid var(--border); cursor: pointer; }
  textarea { width: 100%; min-height: 64px; padding: 8px 10px; border: 1px solid var(--border); border-radius: 6px; font-family: inherit; font-size: 13px; }
  .footer-nav { display: flex; justify-content: space-between; align-items: center; margin-top: 14px; }
</style>
</head>
<body>
<header>
  <h1>履修アドバイザーAI 定性評価アンケート（実験 B）</h1>
  <div class="toolbar">
    <input id="evaluatorId" type="text" placeholder="評価者ID (例: tanaka)" />
    <select id="catFilter">
      <option value="all">全カテゴリ</option>
      <option value="todo">未完了のみ</option>
      <option value="cat1_semantic">Cat1: 抽象テーマ</option>
      <option value="cat2_metadata">Cat2: 属性絞り込み</option>
      <option value="cat3_prereq">Cat3: 履修順序・前提</option>
      <option value="cat4_substitution">Cat4: 代替・衝突回避</option>
    </select>
    <button class="btn btn-ghost" onclick="importJsonPrompt()">途中JSON読込</button>
    <input id="importFile" type="file" accept=".json" style="display:none" onchange="importJsonFile(event)" />
    <button class="btn btn-success" onclick="downloadJson()">回答データを JSON で保存</button>
  </div>
</header>

<main>
  <div class="status-bar">
    <div class="progress-wrap">
      <div id="progressText">完了: 0 / 0 問</div>
      <div class="progress-track"><div id="progressFill" class="progress-fill"></div></div>
    </div>
    <div style="font-size:12.5px; color:var(--muted);">※ すべての回答（Method A〜D）は匿名化・ランダム順で表示されています。完了後「回答データを JSON で保存」から返送してください。</div>
  </div>

  <div id="qNav" class="q-nav"></div>
  <div id="questionArea"></div>
  <div id="candidatesGrid" class="grid"></div>
  <div id="evalPanel" class="eval-panel"></div>

  <div class="footer-nav">
    <button class="btn btn-light" onclick="moveQuestion(-1)">← 前の質問</button>
    <div style="display:flex; gap:10px;">
      <button class="btn btn-primary" onclick="moveQuestion(1)">次の質問 →</button>
      <button class="btn btn-success" onclick="downloadJson()">JSON を保存して完了</button>
    </div>
  </div>
</main>

<script id="survey-data" type="application/json">__SURVEY_JSON__</script>
<script>
const SURVEY = JSON.parse(document.getElementById("survey-data").textContent);
const STORAGE_KEY = "cn_exp_b_survey_" + (SURVEY.dataset_id || "v1");
const REASON_TAGS = [
  "履修順序・前提の説明が的確",
  "年次・学期・曜限などの条件に忠実",
  "関連科目・代替案の提案が役立つ",
  "文章が自然で読みやすい",
  "根拠となる科目番号が信頼できる"
];

let state = loadState();
let currentIdx = 0;

function loadState() {
  try {
    const raw = localStorage.getItem(STORAGE_KEY);
    if (raw) return JSON.parse(raw);
  } catch (e) {}
  return { evaluator_id: "", answers: {} };
}

function saveState() {
  try {
    localStorage.setItem(STORAGE_KEY, JSON.stringify(state));
  } catch (e) {}
}

function isCompleteItem(item) {
  const rec = state.answers[item.question_id];
  if (!rec || !rec.ranks) return false;
  const rankVals = Object.values(rec.ranks).filter(v => v >= 1 && v <= item.candidates.length);
  if (rankVals.length !== item.candidates.length) return false;
  return new Set(rankVals).size === item.candidates.length;
}

function getFilteredIndices() {
  const f = document.getElementById("catFilter").value;
  const out = [];
  SURVEY.items.forEach((it, idx) => {
    if (f === "all") out.push(idx);
    else if (f === "todo") { if (!isCompleteItem(it)) out.push(idx); }
    else if (it.category === f) out.push(idx);
  });
  return out;
}

function ensureRec(qid) {
  if (!state.answers[qid]) {
    state.answers[qid] = { ranks: {}, ratings: {}, reason_tags: [], comment: "" };
  }
  return state.answers[qid];
}

function renderAll() {
  document.getElementById("evaluatorId").value = state.evaluator_id || "";
  const doneCount = SURVEY.items.filter(isCompleteItem).length;
  document.getElementById("progressText").textContent = `完了: ${doneCount} / ${SURVEY.items.length} 問`;
  document.getElementById("progressFill").style.width = SURVEY.items.length ? `${Math.round(100 * doneCount / SURVEY.items.length)}%` : "0%";

  const visible = getFilteredIndices();
  if (visible.length && !visible.includes(currentIdx)) currentIdx = visible[0];

  const nav = document.getElementById("qNav");
  nav.innerHTML = "";
  visible.forEach(idx => {
    const it = SURVEY.items[idx];
    const btn = document.createElement("button");
    btn.className = "q-pill" + (idx === currentIdx ? " active" : "") + (isCompleteItem(it) ? " done" : "");
    btn.textContent = it.question_id;
    btn.onclick = () => { currentIdx = idx; renderAll(); };
    nav.appendChild(btn);
  });

  if (!SURVEY.items.length) return;
  const item = SURVEY.items[currentIdx];
  const rec = ensureRec(item.question_id);

  document.getElementById("questionArea").innerHTML = `
    <div class="question-card">
      <span class="cat-badge">${item.category}</span>
      <span style="margin-left:8px; font-size:13px; color:var(--muted);">ID: ${item.question_id}</span>
      <div class="q-text">${escapeHtml(item.question)}</div>
      ${item.context_note ? `<div style="font-size:13px; color:var(--muted);">${escapeHtml(item.context_note)}</div>` : ""}
    </div>
  `;

  const grid = document.getElementById("candidatesGrid");
  grid.innerHTML = "";
  item.candidates.forEach(cand => {
    const r = rec.ranks[cand.blind_label] || "";
    const score = rec.ratings[cand.blind_label] || 0;
    const card = document.createElement("div");
    card.className = "cand-card" + (String(r) === "1" ? " rank-1" : "");

    const citedHtml = (cand.cited_display || []).map(x => `<span class="cited-tag">${escapeHtml(x)}</span>`).join("");
    let likertHtml = "";
    for (let s = 1; s <= 5; s++) {
      likertHtml += `<button type="button" class="${score === s ? "selected" : ""}" onclick="setRating('${item.question_id}', '${cand.blind_label}', ${s})">${s}</button>`;
    }
    let rankOptions = `<option value="">順位を選択</option>`;
    for (let rk = 1; rk <= item.candidates.length; rk++) {
      rankOptions += `<option value="${rk}" ${Number(r) === rk ? "selected" : ""}>${rk} 位</option>`;
    }

    card.innerHTML = `
      <div class="cand-head">
        <span class="cand-label">${cand.blind_label}</span>
        <select class="rank-select" onchange="setRank('${item.question_id}', '${cand.blind_label}', this.value)">
          ${rankOptions}
        </select>
      </div>
      <div class="cand-body">${escapeHtml(cand.answer || "(回答なし)")}</div>
      <div class="cited-box">引用科目 (${(cand.cited_display || []).length}件): ${citedHtml || "なし"}</div>
      <div class="rate-row">
        <span style="font-size:12px; color:var(--muted);">納得度 (1:不満 〜 5:大変満足):</span>
        <div class="likert">${likertHtml}</div>
      </div>
    `;
    grid.appendChild(card);
  });

  const panel = document.getElementById("evalPanel");
  const tagsHtml = REASON_TAGS.map(tag => {
    const checked = (rec.reason_tags || []).includes(tag) ? "checked" : "";
    return `<label><input type="checkbox" ${checked} onchange="toggleTag('${item.question_id}', '${tag}', this.checked)" />${escapeHtml(tag)}</label>`;
  }).join("");
  panel.innerHTML = `
    <div style="font-weight:700; font-size:14px;">1位を選んだ主な理由・総評（任意）</div>
    <div class="tags-row">${tagsHtml}</div>
    <textarea placeholder="各回答で良かった点・不自然だった点・誤りに気付いた点など..." oninput="setComment('${item.question_id}', this.value)">${escapeHtml(rec.comment || "")}</textarea>
  `;
}

function setRating(qid, label, val) {
  const rec = ensureRec(qid);
  rec.ratings[label] = val;
  saveState();
  renderAll();
}

function setRank(qid, label, val) {
  const rec = ensureRec(qid);
  if (!val) {
    delete rec.ranks[label];
  } else {
    const num = Number(val);
    for (const [k, v] of Object.entries(rec.ranks)) {
      if (k !== label && Number(v) === num) delete rec.ranks[k];
    }
    rec.ranks[label] = num;
  }
  saveState();
  renderAll();
}

function toggleTag(qid, tag, checked) {
  const rec = ensureRec(qid);
  const s = new Set(rec.reason_tags || []);
  if (checked) s.add(tag); else s.delete(tag);
  rec.reason_tags = Array.from(s);
  saveState();
}

function setComment(qid, val) {
  ensureRec(qid).comment = val;
  saveState();
}

function moveQuestion(delta) {
  const visible = getFilteredIndices();
  const pos = visible.indexOf(currentIdx);
  if (pos === -1) return;
  const nextPos = Math.max(0, Math.min(visible.length - 1, pos + delta));
  currentIdx = visible[nextPos];
  renderAll();
  window.scrollTo({ top: 0, behavior: "smooth" });
}

function downloadJson() {
  const evalId = (document.getElementById("evaluatorId").value || "anonymous").trim();
  state.evaluator_id = evalId;
  saveState();
  const out = {
    dataset_id: SURVEY.dataset_id,
    evaluator_id: evalId,
    exported_at: new Date().toISOString(),
    completed_count: SURVEY.items.filter(isCompleteItem).length,
    total_questions: SURVEY.items.length,
    responses: state.answers
  };
  const blob = new Blob([JSON.stringify(out, null, 2)], { type: "application/json" });
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  const safeId = evalId.replace(/[^a-zA-Z0-9_-]+/g, "_") || "anonymous";
  a.href = url;
  a.download = `exp_b_response_${safeId}.json`;
  a.click();
  URL.revokeObjectURL(url);
}

function importJsonPrompt() { document.getElementById("importFile").click(); }
function importJsonFile(ev) {
  const f = ev.target.files[0];
  if (!f) return;
  const reader = new FileReader();
  reader.onload = () => {
    try {
      const obj = JSON.parse(reader.result);
      if (obj.responses) state.answers = obj.responses;
      if (obj.evaluator_id) state.evaluator_id = obj.evaluator_id;
      saveState();
      renderAll();
    } catch (e) { alert("JSON の読み込みに失敗しました"); }
  };
  reader.readAsText(f);
}

function escapeHtml(str) {
  return String(str || "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

document.getElementById("evaluatorId").addEventListener("input", e => {
  state.evaluator_id = e.target.value;
  saveState();
});
document.getElementById("catFilter").addEventListener("change", () => renderAll());
renderAll();
</script>
</body>
</html>
"""


def build_survey_kit(
    *,
    runs_jsonl: Path = DEFAULT_RUNS_JSONL,
    kit_dir: Path = DEFAULT_KIT_DIR,
    zip_path: Path = DEFAULT_ZIP_PATH,
    blind_key_path: Path = DEFAULT_KEY_PATH,
    seed: int = 20261208,
) -> dict[str, Any]:
    """実験 A JSONL からブラインド化した配布用 HTML/ZIP アンケートキットを生成する。"""
    records = [
        json.loads(line)
        for line in runs_jsonl.read_text("utf-8").splitlines()
        if line.strip()
    ]
    by_qid: dict[str, dict[str, dict[str, Any]]] = defaultdict(dict)
    q_meta: dict[str, dict[str, Any]] = {}
    for rec in records:
        if rec.get("error"):
            continue
        qid = str(rec["question_id"])
        by_qid[qid][str(rec["condition"])] = rec
        q_meta.setdefault(qid, {"category": rec["category"], "question": rec["question"]})

    blind_key: dict[str, dict[str, str]] = {}
    items: list[dict[str, Any]] = []
    dataset_hash = hashlib.sha256(runs_jsonl.read_bytes()).hexdigest()[:12]

    for qid in sorted(by_qid):
        cond_map = by_qid[qid]
        conds = sorted(cond_map)
        rng = random.Random(f"{seed}:{qid}")
        shuffled = list(conds)
        rng.shuffle(shuffled)

        label_map: dict[str, str] = {}
        candidates: list[dict[str, Any]] = []
        for idx, cond in enumerate(shuffled):
            label = BLIND_LABELS[idx] if idx < len(BLIND_LABELS) else f"Method {idx + 1}"
            label_map[label] = cond
            rec = cond_map[cond]
            titles = rec.get("cited_titles") or []
            codes = rec.get("cited_codes") or []
            cited_display = [
                f"{titles[i]} [{codes[i]}]" if i < len(titles) else f"[{codes[i]}]"
                for i in range(len(codes))
            ]
            candidates.append(
                {
                    "blind_label": label,
                    "answer": rec.get("answer") or "",
                    "cited_display": cited_display,
                }
            )
        blind_key[qid] = label_map
        items.append(
            {
                "question_id": qid,
                "category": q_meta[qid]["category"],
                "question": q_meta[qid]["question"],
                "context_note": "",
                "candidates": candidates,
            }
        )

    survey_payload = {"dataset_id": f"kansai_exp_b_{dataset_hash}", "seed": seed, "items": items}
    embedded_json = json.dumps(survey_payload, ensure_ascii=False).replace("</", "<\\/")
    html = _HTML_TEMPLATE.replace("__SURVEY_JSON__", embedded_json)

    # blind_key は配布フォルダの外に隔離保存する
    blind_key_path.parent.mkdir(parents=True, exist_ok=True)
    blind_key_path.write_text(json.dumps({"seed": seed, "dataset_id": survey_payload["dataset_id"], "mapping": blind_key}, ensure_ascii=False, indent=2) + "\n", "utf-8")

    kit_dir.mkdir(parents=True, exist_ok=True)
    html_path = kit_dir / "index.html"
    readme_path = kit_dir / "README.txt"
    html_path.write_text(html, "utf-8")
    readme_path.write_text(_README_TEXT, "utf-8")

    zip_path.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.write(html_path, arcname="exp_b_survey_kit/index.html")
        zf.write(readme_path, arcname="exp_b_survey_kit/README.txt")

    return {
        "questions_included": len(items),
        "kit_dir": str(kit_dir),
        "zip_path": str(zip_path),
        "blind_key_path": str(blind_key_path),
    }


def _kendall_w(rank_matrices: list[list[list[float]]]) -> float | None:
    """複数評価者間の順位一致度 Kendall's W を計算する（評価者 >= 2・全順位回答済みの設問対象）。"""
    ws: list[float] = []
    for mat in rank_matrices:
        m = len(mat)  # raters
        if m < 2 or not mat[0]:
            continue
        n = len(mat[0])  # methods
        if n < 2:
            continue
        col_sums = [sum(mat[r][c] for r in range(m)) for c in range(n)]
        mean_sum = m * (n + 1) / 2.0
        s = sum((cs - mean_sum) ** 2 for cs in col_sums)
        denom = (m**2) * (n**3 - n) / 12.0
        if denom > 0:
            ws.append(s / denom)
    return statistics.fmean(ws) if ws else None


def aggregate_survey_responses(
    *,
    responses_dir: Path,
    blind_key_path: Path = DEFAULT_KEY_PATH,
    runs_jsonl: Path | None = DEFAULT_RUNS_JSONL,
    summary_md_path: Path = DEFAULT_SUMMARY_MD,
    summary_json_path: Path = DEFAULT_SUMMARY_JSON,
) -> dict[str, Any]:
    """回収した複数人の回答 JSON を blind_key.json で復元し集計レポートを出力する。"""
    key_obj = json.loads(blind_key_path.read_text("utf-8"))
    mapping: dict[str, dict[str, str]] = key_obj["mapping"]

    cat_by_qid: dict[str, str] = {}
    if runs_jsonl and runs_jsonl.exists():
        for line in runs_jsonl.read_text("utf-8").splitlines():
            if line.strip():
                r = json.loads(line)
                cat_by_qid.setdefault(str(r["question_id"]), str(r["category"]))

    response_files = sorted(responses_dir.glob("*.json"))
    if not response_files:
        raise FileNotFoundError(f"No JSON response files found in {responses_dir}")

    ranks_by_cond: dict[str, list[int]] = defaultdict(list)
    ratings_by_cond: dict[str, list[int]] = defaultdict(list)
    wins_by_cond: Counter[str] = Counter()
    tags_by_top_cond: dict[str, Counter[str]] = defaultdict(Counter)
    by_cat_wins: dict[str, Counter[str]] = defaultdict(Counter)
    by_cat_ranks: dict[str, dict[str, list[int]]] = defaultdict(lambda: defaultdict(list))
    per_qid_rater_vectors: dict[str, list[dict[str, float]]] = defaultdict(list)
    evaluator_summaries: list[dict[str, Any]] = []

    for rf in response_files:
        data = json.loads(rf.read_text("utf-8"))
        eval_id = str(data.get("evaluator_id") or rf.stem)
        answers: dict[str, Any] = data.get("responses") or {}
        eval_completed = 0
        for qid, rec in answers.items():
            q_map = mapping.get(qid)
            if not q_map:
                continue
            r_ranks = rec.get("ranks") or {}
            r_ratings = rec.get("ratings") or {}
            cond_ranks_for_q: dict[str, float] = {}
            top_cond: str | None = None
            for blind_label, cond in q_map.items():
                if blind_label in r_ranks and r_ranks[blind_label]:
                    rk = int(r_ranks[blind_label])
                    ranks_by_cond[cond].append(rk)
                    cond_ranks_for_q[cond] = float(rk)
                    cat = cat_by_qid.get(qid, "unknown")
                    by_cat_ranks[cat][cond].append(rk)
                    if rk == 1:
                        top_cond = cond
                        wins_by_cond[cond] += 1
                        by_cat_wins[cat][cond] += 1
                if blind_label in r_ratings and r_ratings[blind_label]:
                    ratings_by_cond[cond].append(int(r_ratings[blind_label]))
            if len(cond_ranks_for_q) == len(q_map):
                eval_completed += 1
                per_qid_rater_vectors[qid].append(cond_ranks_for_q)
            if top_cond is not None:
                for tag in rec.get("reason_tags") or []:
                    tags_by_top_cond[top_cond][str(tag)] += 1
        evaluator_summaries.append({"evaluator_id": eval_id, "file": rf.name, "ranked_questions": eval_completed})

    all_conds = sorted({c for qm in mapping.values() for c in qm.values()})
    rank_matrices: list[list[list[float]]] = []
    for vecs in per_qid_rater_vectors.values():
        if len(vecs) >= 2:
            mat = [[v[c] for c in all_conds if c in v] for v in vecs]
            if all(len(row) == len(all_conds) for row in mat):
                rank_matrices.append(mat)
    kendall_w = _kendall_w(rank_matrices)

    total_wins = sum(wins_by_cond.values())
    cond_stats: dict[str, Any] = {}
    for cond in all_conds:
        rks = ranks_by_cond.get(cond, [])
        rts = ratings_by_cond.get(cond, [])
        cond_stats[cond] = {
            "n_ranked": len(rks),
            "wins_1st": wins_by_cond[cond],
            "win_rate": (wins_by_cond[cond] / total_wins) if total_wins else 0.0,
            "mean_rank": statistics.fmean(rks) if rks else None,
            "mean_rating": statistics.fmean(rts) if rts else None,
            "top_reason_tags": dict(tags_by_top_cond[cond]),
        }

    cat_stats: dict[str, Any] = {}
    for cat in sorted(by_cat_ranks):
        cat_total_wins = sum(by_cat_wins[cat].values())
        cat_stats[cat] = {
            cond: {
                "wins_1st": by_cat_wins[cat][cond],
                "win_rate": (by_cat_wins[cat][cond] / cat_total_wins) if cat_total_wins else 0.0,
                "mean_rank": statistics.fmean(by_cat_ranks[cat][cond]) if by_cat_ranks[cat][cond] else None,
            }
            for cond in all_conds
        }

    summary = {
        "evaluators": evaluator_summaries,
        "total_questions_ranked": total_wins,
        "kendall_w": kendall_w,
        "conditions": cond_stats,
        "by_category": cat_stats,
    }

    lines = [
        "# 実験 B: 定性評価アンケート集計結果",
        "",
        f"- 評価者数: **{len(evaluator_summaries)}** 名 / 総 1 位投票数: **{total_wins}** 票",
        f"- 評価者間順位一致度 (Kendall's W): `{kendall_w:.3f}`" if kendall_w is not None else "- 評価者間順位一致度 (Kendall's W): N/A (複数評価者の完全一致設問なし)",
        "",
        "| Condition | 1st Wins | Win Rate | Mean Rank (lower=better) | Mean Rating (1-5) |",
        "| :--- | ---: | ---: | ---: | ---: |",
    ]
    for cond, st in cond_stats.items():
        mr = f"{st['mean_rank']:.2f}" if st["mean_rank"] is not None else "-"
        rt = f"{st['mean_rating']:.2f}" if st["mean_rating"] is not None else "-"
        lines.append(f"| {cond} | {st['wins_1st']} | {st['win_rate']:.1%} | {mr} | {rt} |")

    summary_json_path.parent.mkdir(parents=True, exist_ok=True)
    summary_json_path.write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", "utf-8")
    summary_md_path.write_text("\n".join(lines) + "\n", "utf-8")
    return summary


def main() -> None:
    parser = argparse.ArgumentParser(description="Build standalone HTML/ZIP qualitative survey or aggregate JSON responses.")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_build = sub.add_parser("build", help="Generate standalone HTML/ZIP survey kit from Exp A runs.")
    p_build.add_argument("--runs", type=Path, default=DEFAULT_RUNS_JSONL)
    p_build.add_argument("--kit-dir", type=Path, default=DEFAULT_KIT_DIR)
    p_build.add_argument("--zip", type=Path, default=DEFAULT_ZIP_PATH)
    p_build.add_argument("--blind-key", type=Path, default=DEFAULT_KEY_PATH)
    p_build.add_argument("--seed", type=int, default=20261208)

    p_agg = sub.add_parser("aggregate", help="Aggregate collected evaluator JSON files.")
    p_agg.add_argument("--responses-dir", type=Path, required=True)
    p_agg.add_argument("--blind-key", type=Path, default=DEFAULT_KEY_PATH)
    p_agg.add_argument("--runs", type=Path, default=DEFAULT_RUNS_JSONL)
    p_agg.add_argument("--summary-md", type=Path, default=DEFAULT_SUMMARY_MD)
    p_agg.add_argument("--summary-json", type=Path, default=DEFAULT_SUMMARY_JSON)

    args = parser.parse_args()
    if args.cmd == "build":
        res = build_survey_kit(
            runs_jsonl=args.runs,
            kit_dir=args.kit_dir,
            zip_path=args.zip,
            blind_key_path=args.blind_key,
            seed=args.seed,
        )
    else:
        res = aggregate_survey_responses(
            responses_dir=args.responses_dir,
            blind_key_path=args.blind_key,
            runs_jsonl=args.runs,
            summary_md_path=args.summary_md,
            summary_json_path=args.summary_json,
        )
    print(json.dumps(res, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
