"""100 問独立生成・GT 検証・NotebookLM エクスポートの単体テスト（外部 API 不要）。"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from experiments.shared import notebooklm_export
from experiments.exp03_kansai_2026.scripts import kansai_100_generator
from experiments.exp03_kansai_2026.scripts import kansai_gt_verifier
from experiments.shared.corpus import load_kansai_bundle


class _FakeModels:
    def generate_content(self, *, model: str, contents: str, config: object) -> SimpleNamespace:
        # prompt 内のシード JSON から seed_id / candidate_slice を拾って有効な応答を返す
        marker = "シード一覧(JSON):\n"
        raw_json = contents.split(marker, 1)[1]
        seeds = json.loads(raw_json)
        items = []
        import hashlib

        for idx, s in enumerate(seeds):
            cands = s.get("candidate_slice") or []
            g2 = [cands[0]["course_code"]] if cands else []
            g1 = [cands[1]["course_code"]] if len(cands) > 1 else []
            digest = hashlib.sha256(s["seed_id"].encode("utf-8")).hexdigest()
            uniq_word = "".join(chr(0x3042 + int(ch, 16) * 2) for ch in digest[:18])
            w1, w2 = uniq_word[:8], uniq_word[8:16]
            items.append(
                {
                    "seed_id": s["seed_id"],
                    "question": f"{w1}を前提として{w2}を学ぶ場合（{s['seed_id']}）の相談です。",
                    "subject_keywords": [w1, w2],
                    "grade2_codes": g2,
                    "grade1_codes": g1,
                    "expected_criteria": "条件に一致する適切な科目を推薦すること",
                    "gt_rationale": "一次データからの独立生成",
                }
            )
        return SimpleNamespace(
            text=json.dumps({"items": items}, ensure_ascii=False),
            usage_metadata=SimpleNamespace(prompt_token_count=100, candidates_token_count=50),
        )


@pytest.mark.data
def test_100_generator_is_independent_and_verifiable(tmp_path: Path):
    assert "experiments.shared.retrievers" not in sys.modules or "kansai_retrievers" not in kansai_100_generator.__dict__

    out_path = tmp_path / "kansai_100_specs.json"
    fake_client = SimpleNamespace(models=_FakeModels())
    specs, meta = kansai_100_generator.generate_100_specs(
        out_path=out_path,
        client=fake_client,
        model="gemini-3.8-flash",
        temperature=0.2,
    )
    assert meta["count"] == 100
    assert len(specs) == 100

    # force=False で上書き拒否
    try:
        kansai_100_generator.generate_100_specs(out_path=out_path, client=fake_client, force=False)
        raised = False
    except FileExistsError:
        raised = True
    assert raised

    bundle = load_kansai_bundle()
    det = kansai_gt_verifier.verify_specs_deterministically(specs, courses=bundle.courses)
    assert det["total_questions"] == 100
    assert det["all_25x4_valid"] is True
    assert det["issue_count"] == 0, det["issues"][:15]

    guide = kansai_gt_verifier.render_verification_guide(specs, courses=bundle.courses, det_report=det)
    assert "```sql" in guide
    assert "```cypher" in guide
    assert "cat1_01" in guide
    assert "cat4_25" in guide


@pytest.mark.data
def test_export_notebooklm_bundle_covers_all_courses(tmp_path: Path):
    res = notebooklm_export.export_notebooklm_bundle(out_dir=tmp_path)
    assert res["total_courses"] == 1029
    assert sum(res["partition_counts"].values()) == 1029
    assert (tmp_path / "kansai_curriculum_and_requirements.md").is_file()
    assert (tmp_path / "notebooklm_sources_manifest.md").is_file()
    assert (tmp_path / "notebooklm_sample_queries.md").is_file()
