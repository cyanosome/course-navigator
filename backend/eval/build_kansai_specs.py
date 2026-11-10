"""kansai_benchmark_dataset.md (SSOT) から 24 問のベンチマーク JSON を実 DB と突き合わせて構築するスクリプト。"""

from __future__ import annotations

import asyncio
import json
from pathlib import Path
from typing import Any

import asyncpg

from eval.kansai_corpus import (
    UNOFFERED_2026_TITLES,
    load_eval_db_config,
    matches_constraints,
    resolve_title_candidates,
)

SPECS_DIR = Path(__file__).resolve().parent / "specs"
RESULTS_DIR = Path(__file__).resolve().parent / "results"
OUTPUT_SPECS = SPECS_DIR / "kansai_query_specs.json"
OUTPUT_RESOLUTION = RESULTS_DIR / "ground_truth_resolution.json"

# Cat 2 のうち、実 DB の開講学期/年次メタデータと原案に事実差異があった 2 問の校正マップ
_CAT2_CALIBRATION: dict[str, dict[str, Any]] = {
    "kansai_cat2_q07": {
        "reason": "実 DB では 物理化学２ が『２年次・春』、プロセス数理 と 熱・統計力学 が『２年次・秋』に開講されているため、SQL WHERE の公正な評価に向けて実 DB 事実に校正",
        "expected_titles": ["物理化学Ⅰ", "物理化学Ⅱ", "数学解析Ⅰ"],
        "forbidden_titles": ["物理化学Ⅲ", "プロセス数理", "熱・統計力学", "環境熱工学", "微分積分Ⅰ"],
    },
    "kansai_cat2_q12": {
        "reason": "実 DB では プロセス最適化工学 が『３年次・春』、シミュレーション演習 が『３年次・秋』に開講されているため、実 DB 事実に校正",
        "expected_titles": ["プロセス制御工学", "シミュレーション演習"],
        "forbidden_titles": ["プロセス最適化工学", "プロセス数理"],
    },
}

RAW_BENCHMARK_SPECS: list[dict[str, Any]] = [
    # --- Cat 1: 意味・抽象テーマ探索 (Q01〜Q06) ---
    {
        "question_id": "kansai_cat1_q01",
        "category": "cat1_semantic_topic",
        "question": "カーボンニュートラルや温室効果ガス削減に直接関わるエネルギー変換技術を基礎から学びたい",
        "persona": {"year": 1, "taken_level": "none", "intent": "社会課題志向・非専門語彙"},
        "query_spec": {
            "mode": "topic",
            "direction": "topic",
            "anchor_title": None,
            "constraints": {},
            "fulltext_query": "カーボンニュートラル OR 温室効果ガス OR エネルギー変換",
            "embedding_text": "カーボンニュートラルや温室効果ガス削減に直接関わるエネルギー変換技術を基礎から学びたい",
        },
        "expected_titles": ["入門エネルギー環境学", "環境熱工学", "電気エネルギー化学", "グリーンケミストリー"],
        "forbidden_titles": ["知的財産権法", "工業製図", "外国書講読Ⅰ"],
    },
    {
        "question_id": "kansai_cat1_q02",
        "category": "cat1_semantic_topic",
        "question": "大気汚染の防止や河川・海洋の水環境浄化、水処理プロセスに関する技術を学びたい",
        "persona": {"year": 1, "taken_level": "none", "intent": "社会課題志向・非専門語彙"},
        "query_spec": {
            "mode": "topic",
            "direction": "topic",
            "anchor_title": None,
            "constraints": {},
            "fulltext_query": "大気汚染 OR 水質浄化 OR 水環境 OR 水処理",
            "embedding_text": "大気汚染の防止や河川・海洋の水環境浄化、水処理プロセスに関する技術を学びたい",
        },
        "expected_titles": ["大気・水環境化学工学", "基礎分離工学", "高度分離工学", "グリーンケミストリー"],
        "forbidden_titles": ["線形代数Ⅰ", "図学", "技術者ビジネス法"],
    },
    {
        "question_id": "kansai_cat1_q03",
        "category": "cat1_semantic_topic",
        "question": "次世代蓄電池や電気エネルギーの化学的変換・蓄電デバイスに関する専門講義はどれか",
        "persona": {"year": 1, "taken_level": "none", "intent": "社会課題志向・非専門語彙"},
        "query_spec": {
            "mode": "topic",
            "direction": "topic",
            "anchor_title": None,
            "constraints": {},
            "fulltext_query": "蓄電池 OR 電気エネルギー OR 蓄電デバイス",
            "embedding_text": "次世代蓄電池や電気エネルギーの化学的変換・蓄電デバイスに関する専門講義はどれか",
        },
        "expected_titles": ["電気エネルギー化学", "エネルギー材料学", "物理化学Ⅱ", "入門エネルギー環境学"],
        "forbidden_titles": ["外国書講読Ⅱ", "フレッシュマンゼミナール", "品質管理"],
    },
    {
        "question_id": "kansai_cat1_q04",
        "category": "cat1_semantic_topic",
        "question": "環境に優しい化学物質の合成や廃棄物を減らすグリーンサステイナブルケミストリーの設計思想を学びたい",
        "persona": {"year": 1, "taken_level": "none", "intent": "社会課題志向・非専門語彙"},
        "query_spec": {
            "mode": "topic",
            "direction": "topic",
            "anchor_title": None,
            "constraints": {},
            "fulltext_query": "グリーンケミストリー OR 環境負荷低減 OR 物質合成",
            "embedding_text": "環境に優しい化学物質の合成や廃棄物を減らすグリーンサステイナブルケミストリーの設計思想を学びたい",
        },
        "expected_titles": ["グリーンケミストリー", "触媒化学工学", "有機化学", "応用反応工学"],
        "forbidden_titles": ["微分積分Ⅰ", "プロセス数理"],
    },
    {
        "question_id": "kansai_cat1_q05",
        "category": "cat1_semantic_topic",
        "question": "ナノ粒子や粉末材料の取り扱い、微粒子を制御する粉体プロセスの基礎理論を学びたい",
        "persona": {"year": 1, "taken_level": "none", "intent": "社会課題志向・非専門語彙"},
        "query_spec": {
            "mode": "topic",
            "direction": "topic",
            "anchor_title": None,
            "constraints": {},
            "fulltext_query": "ナノ粒子 OR 粉末材料 OR 微粒子 OR 粉体プロセス",
            "embedding_text": "ナノ粒子や粉末材料の取り扱い、微粒子を制御する粉体プロセスの基礎理論を学びたい",
        },
        "expected_titles": ["粉体工学", "機能性材料学", "応用界面工学"],
        "forbidden_titles": ["情報処理演習", "技術者ビジネス法"],
    },
    {
        "question_id": "kansai_cat1_q06",
        "category": "cat1_semantic_topic",
        "question": "化学工場の安全管理やリスクアセスメント、技術者としての倫理・法規を体系的に学びたい",
        "persona": {"year": 1, "taken_level": "none", "intent": "社会課題志向・非専門語彙"},
        "query_spec": {
            "mode": "topic",
            "direction": "topic",
            "anchor_title": None,
            "constraints": {},
            "fulltext_query": "安全管理 OR リスクアセスメント OR 技術者倫理 OR 法規",
            "embedding_text": "化学工場の安全管理やリスクアセスメント、技術者としての倫理・法規を体系的に学びたい",
        },
        "expected_titles": ["化学技術の安全と倫理", "技術者ビジネス法", "知的財産権法", "品質管理"],
        "forbidden_titles": ["物理化学実験", "数学解析Ⅰ"],
    },
    # --- Cat 2: 属性制約付き探索 (Q07〜Q12) ---
    {
        "question_id": "kansai_cat2_q07",
        "category": "cat2_metadata_constrained",
        "question": "2年次春学期に開講される科目のうち、物理化学や熱力学の数理的基礎を扱う講義は？",
        "persona": {"year": 2, "taken_level": "1y", "intent": "時間割制約下での選択"},
        "query_spec": {
            "mode": "topic",
            "direction": "topic",
            "anchor_title": None,
            "constraints": {"year": 2, "term": "春学期"},
            "fulltext_query": "物理化学 OR 熱力学 OR 数理",
            "embedding_text": "物理化学や熱力学の数理的基礎",
        },
        "expected_titles": ["物理化学Ⅰ", "プロセス数理", "熱・統計力学"],
        "forbidden_titles": ["物理化学Ⅱ", "物理化学Ⅲ", "環境熱工学", "微分積分Ⅰ"],
    },
    {
        "question_id": "kansai_cat2_q08",
        "category": "cat2_metadata_constrained",
        "question": "2年次秋学期に履修可能な科目のうち、有機化合物の構造や合成反応を扱う講義は？",
        "persona": {"year": 2, "taken_level": "1y", "intent": "時間割制約下での選択"},
        "query_spec": {
            "mode": "topic",
            "direction": "topic",
            "anchor_title": None,
            "constraints": {"year": 2, "term": "秋学期"},
            "fulltext_query": "有機化合物 OR 有機化学 OR 合成反応",
            "embedding_text": "有機化合物の構造や合成反応",
        },
        "expected_titles": ["応用有機化学", "機器分析化学"],
        "forbidden_titles": ["有機化学", "有機化学反応論", "基礎分析化学"],
    },
    {
        "question_id": "kansai_cat2_q09",
        "category": "cat2_metadata_constrained",
        "question": "1年次秋学期に履修できる基礎数理科目のうち、線形代数や微積分の応用を扱う科目は？",
        "persona": {"year": 1, "taken_level": "none", "intent": "時間割制約下での選択"},
        "query_spec": {
            "mode": "topic",
            "direction": "topic",
            "anchor_title": None,
            "constraints": {"year": 1, "term": "秋学期"},
            "fulltext_query": "線形代数 OR 微分積分 OR 量論",
            "embedding_text": "線形代数や微積分の応用",
        },
        "expected_titles": ["線形代数Ⅱ", "微分積分Ⅱ・演習Ⅱ", "プロセス量論及び演習"],
        "forbidden_titles": ["線形代数Ⅰ", "プロセス数理", "数学解析Ⅰ"],
    },
    {
        "question_id": "kansai_cat2_q10",
        "category": "cat2_metadata_constrained",
        "question": "3年次春学期に開講される専門科目のうち、流体の流れや移動現象を扱う講義は？",
        "persona": {"year": 3, "taken_level": "2y", "intent": "時間割制約下での選択"},
        "query_spec": {
            "mode": "topic",
            "direction": "topic",
            "anchor_title": None,
            "constraints": {"year": 3, "term": "春学期"},
            "fulltext_query": "流体 OR 移動現象 OR ユニットオペレーション",
            "embedding_text": "流体の流れや移動現象",
        },
        "expected_titles": ["流体工学", "ユニットオペレーション演習Ⅱ"],
        "forbidden_titles": ["ユニットオペレーションⅠ", "大気・水環境化学工学"],
    },
    {
        "question_id": "kansai_cat2_q11",
        "category": "cat2_metadata_constrained",
        "question": "2年次春学期に開講される科目のうち、物質の分析手法や実験技術を学ぶ科目は？",
        "persona": {"year": 2, "taken_level": "1y", "intent": "時間割制約下での選択"},
        "query_spec": {
            "mode": "topic",
            "direction": "topic",
            "anchor_title": None,
            "constraints": {"year": 2, "term": "春学期"},
            "fulltext_query": "分析化学 OR 実験技術",
            "embedding_text": "物質の分析手法や実験技術",
        },
        "expected_titles": ["基礎分析化学", "分析化学実験"],
        "forbidden_titles": ["機器分析化学", "化学実験", "化学工学実験"],
    },
    {
        "question_id": "kansai_cat2_q12",
        "category": "cat2_metadata_constrained",
        "question": "3年次秋学期に開講される科目のうち、化学プロセスの自動化や制御工学を学ぶ科目は？",
        "persona": {"year": 3, "taken_level": "2y", "intent": "時間割制約下での選択"},
        "query_spec": {
            "mode": "topic",
            "direction": "topic",
            "anchor_title": None,
            "constraints": {"year": 3, "term": "秋学期"},
            "fulltext_query": "プロセス制御 OR 最適化 OR シミュレーション",
            "embedding_text": "化学プロセスの自動化や制御工学",
        },
        "expected_titles": ["プロセス制御工学", "プロセス最適化工学"],
        "forbidden_titles": ["プロセス数理", "シミュレーション演習"],
    },
    # --- Cat 3: 前提条件・履修シーケンス探索 (Q13〜Q18) ---
    {
        "question_id": "kansai_cat3_q13",
        "category": "cat3_prerequisite_sequence",
        "question": "（既修得: 1年次基礎のみ）3年次の『化学プラント設計』を履修したいが、事前に必ず修得しておくべき前提科目と、今学期取るべき順序は？",
        "persona": {"year": 2, "taken_level": "1y", "target_course": "化学プラント設計"},
        "query_spec": {
            "mode": "prereq",
            "direction": "backward",
            "anchor_title": "化学プラント設計",
            "constraints": {},
            "fulltext_query": "化学プラント設計",
            "embedding_text": "化学プラント設計 前提科目 履修順序",
        },
        "expected_titles": ["ユニットオペレーションⅠ", "ユニットオペレーションⅡ", "反応工学", "ユニットオペレーション演習Ⅱ"],
        "forbidden_titles": ["特別研究Ⅰ", "大気・水環境化学工学"],
    },
    {
        "question_id": "kansai_cat3_q14",
        "category": "cat3_prerequisite_sequence",
        "question": "（既修得: 1年次基礎のみ）3年次の『プロセス制御工学』を学ぶために事前に必要な数理・基礎工学の前提科目ツリーは何か？",
        "persona": {"year": 2, "taken_level": "1y", "target_course": "プロセス制御工学"},
        "query_spec": {
            "mode": "prereq",
            "direction": "backward",
            "anchor_title": "プロセス制御工学",
            "constraints": {},
            "fulltext_query": "プロセス制御工学",
            "embedding_text": "プロセス制御工学 前提科目 数理 基礎工学",
        },
        "expected_titles": ["プロセス数理", "数学解析Ⅰ", "ユニットオペレーションⅠ"],
        "forbidden_titles": ["プロセス最適化工学", "特別研究Ⅰ"],
    },
    {
        "question_id": "kansai_cat3_q15",
        "category": "cat3_prerequisite_sequence",
        "question": "（既修得: 1年次基礎＋2年春ユニットⅠ）次に『ユニットオペレーション演習Ⅱ』に進むために必要な履修ステップは？",
        "persona": {"year": 2, "taken_level": "1y_plus_unitop1", "target_course": "ユニットオペレーション演習Ⅱ"},
        "query_spec": {
            "mode": "prereq",
            "direction": "backward",
            "anchor_title": "ユニットオペレーション演習Ⅱ",
            "constraints": {},
            "fulltext_query": "ユニットオペレーション演習",
            "embedding_text": "ユニットオペレーション演習Ⅱ 前提 履修ステップ",
        },
        "expected_titles": ["ユニットオペレーションⅡ", "ユニットオペレーション演習Ⅰ"],
        "forbidden_titles": ["化学プラント設計", "基礎化学英語"],
    },
    {
        "question_id": "kansai_cat3_q16",
        "category": "cat3_prerequisite_sequence",
        "question": "（既修得: 1年次基礎のみ）3年次の『有機化学反応論』を受講するために事前に押さえておくべき講義・実験科目は？",
        "persona": {"year": 2, "taken_level": "1y", "target_course": "有機化学反応論"},
        "query_spec": {
            "mode": "prereq",
            "direction": "backward",
            "anchor_title": "有機化学反応論",
            "constraints": {},
            "fulltext_query": "有機化学反応論",
            "embedding_text": "有機化学反応論 前提科目 有機化学 実験",
        },
        "expected_titles": ["有機化学", "応用有機化学", "有機化学実験"],
        "forbidden_titles": ["触媒化学工学", "高度分離工学"],
    },
    {
        "question_id": "kansai_cat3_q17",
        "category": "cat3_prerequisite_sequence",
        "question": "（既修得: 1年次基礎のみ）3年次の『応用反応工学』を履修するための前提条件を満たすパスは何か？",
        "persona": {"year": 2, "taken_level": "1y", "target_course": "応用反応工学"},
        "query_spec": {
            "mode": "prereq",
            "direction": "backward",
            "anchor_title": "応用反応工学",
            "constraints": {},
            "fulltext_query": "応用反応工学",
            "embedding_text": "応用反応工学 前提条件 パス 反応工学",
        },
        "expected_titles": ["反応工学", "物理化学Ⅰ", "プロセス数理"],
        "forbidden_titles": ["特別講義Ⅰ", "品質管理"],
    },
    {
        "question_id": "kansai_cat3_q18",
        "category": "cat3_prerequisite_sequence",
        "question": "（既修得: 1〜2年次全科目）4年次の『特別研究Ⅰ』に着手するために3年次秋までに修得完了していなければならない基幹科目は？",
        "persona": {"year": 3, "taken_level": "2y", "target_course": "特別研究Ⅰ"},
        "query_spec": {
            "mode": "prereq",
            "direction": "backward",
            "anchor_title": "特別研究Ⅰ",
            "constraints": {},
            "fulltext_query": "特別研究",
            "embedding_text": "特別研究Ⅰ 着手要件 基幹科目 卒業研究",
        },
        "expected_titles": ["化学工学実験", "有機化学実験", "外国書講読Ⅰ", "外国書講読Ⅱ"],
        "forbidden_titles": ["特別研究Ⅱ"],
    },
    # --- Cat 4: カリキュラム補完・類似代替探索 (Q19〜Q24) ---
    {
        "question_id": "kansai_cat4_q19",
        "category": "cat4_curriculum_substitution",
        "question": "時間割が重複して3年の『環境熱工学』が履修できない。同じエネルギー熱工学分野の内容を学び、科目群要件を満たせる代替科目は何か？",
        "persona": {"year": 3, "taken_level": "2y", "conflict_course": "環境熱工学"},
        "query_spec": {
            "mode": "similar",
            "direction": "group_similar",
            "anchor_title": "環境熱工学",
            "constraints": {},
            "fulltext_query": "環境熱工学 OR 熱工学 OR エネルギー",
            "embedding_text": "環境熱工学 代替 熱エネルギー工学",
        },
        "expected_titles": ["熱・統計力学", "電気エネルギー化学", "流体工学"],
        "forbidden_titles": ["技術者ビジネス法"],
        "required_group": "G_3Y_AppChemEng",
    },
    {
        "question_id": "kansai_cat4_q20",
        "category": "cat4_curriculum_substitution",
        "question": "『大気・水環境化学工学』を履修できない場合、環境保全技術や水処理工学を代替して学べる科目群内の関連科目は？",
        "persona": {"year": 3, "taken_level": "2y", "conflict_course": "大気・水環境化学工学"},
        "query_spec": {
            "mode": "similar",
            "direction": "group_similar",
            "anchor_title": "大気・水環境化学工学",
            "constraints": {},
            "fulltext_query": "大気・水環境化学工学 OR 分離工学 OR 環境",
            "embedding_text": "大気・水環境化学工学 代替 環境保全 水処理",
        },
        "expected_titles": ["高度分離工学", "基礎分離工学", "グリーンケミストリー"],
        "forbidden_titles": ["プロセス制御工学", "図学"],
        "required_group": "G_3Y_AppChemEng",
    },
    {
        "question_id": "kansai_cat4_q21",
        "category": "cat4_curriculum_substitution",
        "question": "『触媒化学工学』の代わりに、物質合成や界面現象の応用を学べる材料・応用化学系の代替科目は？",
        "persona": {"year": 3, "taken_level": "2y", "conflict_course": "触媒化学工学"},
        "query_spec": {
            "mode": "similar",
            "direction": "group_similar",
            "anchor_title": "触媒化学工学",
            "constraints": {},
            "fulltext_query": "触媒化学工学 OR 界面 OR 材料",
            "embedding_text": "触媒化学工学 代替 物質合成 界面現象 材料",
        },
        "expected_titles": ["応用界面工学", "機能性材料学", "応用反応工学"],
        "forbidden_titles": ["知的財産権法", "フレッシュマンゼミナール"],
        "required_group": "G_3Y_OrgCatal",
    },
    {
        "question_id": "kansai_cat4_q22",
        "category": "cat4_curriculum_substitution",
        "question": "『プロセス最適化工学』が取れない場合、システムの数値計算やシミュレーション手法を学べる代替科目は？",
        "persona": {"year": 3, "taken_level": "2y", "conflict_course": "プロセス最適化工学"},
        "query_spec": {
            "mode": "similar",
            "direction": "group_similar",
            "anchor_title": "プロセス最適化工学",
            "constraints": {},
            "fulltext_query": "プロセス最適化工学 OR シミュレーション OR 制御",
            "embedding_text": "プロセス最適化工学 代替 数値計算 シミュレーション",
        },
        "expected_titles": ["シミュレーション演習", "プロセス制御工学", "プロセス数理"],
        "forbidden_titles": ["有機化学実験", "外国書講読Ⅰ"],
        "required_group": "G_3Y_AppChemEng",
    },
    {
        "question_id": "kansai_cat4_q23",
        "category": "cat4_curriculum_substitution",
        "question": "『電気エネルギー化学』の代わりに、エネルギー変換や新材料を学べる科目群内の類似科目は？",
        "persona": {"year": 3, "taken_level": "2y", "conflict_course": "電気エネルギー化学"},
        "query_spec": {
            "mode": "similar",
            "direction": "group_similar",
            "anchor_title": "電気エネルギー化学",
            "constraints": {},
            "fulltext_query": "電気エネルギー化学 OR 材料 OR エネルギー",
            "embedding_text": "電気エネルギー化学 代替 エネルギー変換 新材料",
        },
        "expected_titles": ["エネルギー材料学", "機能性材料学", "入門エネルギー環境学"],
        "forbidden_titles": ["工業製図", "基礎分析化学"],
        "required_group": "G_3Y_MatEnergy",
    },
    {
        "question_id": "kansai_cat4_q24",
        "category": "cat4_curriculum_substitution",
        "question": "『高度分離工学』が履修できない場合、物質の分離・精製プロセスを学べる基礎科目または関連科目は？",
        "persona": {"year": 3, "taken_level": "2y", "conflict_course": "高度分離工学"},
        "query_spec": {
            "mode": "similar",
            "direction": "group_similar",
            "anchor_title": "高度分離工学",
            "constraints": {},
            "fulltext_query": "高度分離工学 OR 基礎分離工学 OR ユニットオペレーション",
            "embedding_text": "高度分離工学 代替 物質分離 精製プロセス",
        },
        "expected_titles": ["基礎分離工学", "ユニットオペレーションⅡ", "応用界面工学"],
        "forbidden_titles": ["化学技術の安全と倫理", "線形代数Ⅱ"],
        "required_group": "G_3Y_AppChemEng",
    },
]


async def build() -> None:
    cfg = load_eval_db_config()
    pg = await asyncpg.connect(
        host=cfg.pg_host,
        port=cfg.pg_port,
        user=cfg.pg_user,
        password=cfg.pg_password,
        database=cfg.pg_name,
    )
    try:
        rows = await pg.fetch(
            "SELECT syllabus_id, course_code, subject_name, year_range, semester FROM courses ORDER BY syllabus_id"
        )
    finally:
        await pg.close()

    by_name: dict[str, list[dict[str, Any]]] = {}
    for r in rows:
        by_name.setdefault(str(r["subject_name"]), []).append(dict(r))

    def _resolve_list(titles: list[str]) -> tuple[list[dict[str, Any]], list[str]]:
        resolved: list[dict[str, Any]] = []
        excluded: list[str] = []
        seen_codes: set[str] = set()
        for t in titles:
            if t in UNOFFERED_2026_TITLES:
                excluded.append(t)
                continue
            matched_rows: list[dict[str, Any]] = []
            for cand in resolve_title_candidates(t):
                matched_rows.extend(by_name.get(cand, []))
            if not matched_rows:
                raise RuntimeError(f"科目名を実 DB で解決できません: {t}")
            for mr in matched_rows:
                cc = str(mr["course_code"])
                if cc not in seen_codes:
                    seen_codes.add(cc)
                    resolved.append(
                        {
                            "raw_title": t,
                            "subject_name": str(mr["subject_name"]),
                            "course_code": cc,
                            "representative_syllabus_id": str(mr["syllabus_id"]),
                            "year_range": mr["year_range"],
                            "semester": mr["semester"],
                        }
                    )
        return resolved, excluded

    # 既修得プロファイルごとの course_code 集合
    codes_1y = {
        str(r["course_code"])
        for r in rows
        if r["year_range"] in ("１年次",)
    }
    codes_2y = codes_1y | {
        str(r["course_code"])
        for r in rows
        if r["year_range"] in ("２年次",)
    }
    unitop1_codes = {r["course_code"] for r in _resolve_list(["ユニットオペレーションⅠ"])[0]}
    taken_profiles = {
        "none": set(),
        "1y": codes_1y,
        "1y_plus_unitop1": codes_1y | unitop1_codes,
        "2y": codes_2y,
    }

    final_specs: list[dict[str, Any]] = []
    resolution_log: list[dict[str, Any]] = []

    for item in RAW_BENCHMARK_SPECS:
        qid = item["question_id"]
        exp_titles = list(item["expected_titles"])
        forb_titles = list(item["forbidden_titles"])
        cal = _CAT2_CALIBRATION.get(qid)
        if cal:
            exp_titles = list(cal["expected_titles"])
            forb_titles = list(cal["forbidden_titles"])

        exp_res, exp_excl = _resolve_list(exp_titles)
        forb_res, forb_excl = _resolve_list(forb_titles)

        anchor_title = item["query_spec"].get("anchor_title")
        anchor_code = None
        if anchor_title:
            a_res, _ = _resolve_list([anchor_title])
            anchor_code = a_res[0]["course_code"]

        taken_level = item["persona"]["taken_level"]
        taken_codes = sorted(taken_profiles[taken_level])

        constraints = item["query_spec"]["constraints"]
        if constraints:
            for e in exp_res:
                if not matches_constraints(e, constraints):
                    raise RuntimeError(f"{qid}: 校正後 Expected が制約と矛盾: {e} vs {constraints}")

        spec_entry = {
            "question_id": qid,
            "category": item["category"],
            "question": item["question"],
            "persona": {
                **item["persona"],
                "taken_course_codes": taken_codes,
            },
            "query_spec": {
                **item["query_spec"],
                "anchor_code": anchor_code,
            },
            "ground_truth": {
                "expected_codes": [e["course_code"] for e in exp_res],
                "expected_titles": [e["subject_name"] for e in exp_res],
                "secondary_codes": [],
                "forbidden_codes": [f["course_code"] for f in forb_res],
                "forbidden_titles": [f["subject_name"] for f in forb_res],
                "prereq_closure_codes": [e["course_code"] for e in exp_res]
                if item["category"] == "cat3_prerequisite_sequence"
                else [],
                "required_group": item.get("required_group"),
            },
        }
        final_specs.append(spec_entry)
        resolution_log.append(
            {
                "question_id": qid,
                "excluded_unoffered_expected": exp_excl,
                "excluded_unoffered_forbidden": forb_excl,
                "metadata_calibration_reason": cal["reason"] if cal else None,
                "expected_resolved": exp_res,
                "forbidden_resolved": forb_res,
                "anchor_code": anchor_code,
            }
        )

    SPECS_DIR.mkdir(parents=True, exist_ok=True)
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    OUTPUT_SPECS.write_text(json.dumps(final_specs, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    OUTPUT_RESOLUTION.write_text(json.dumps(resolution_log, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"[OK] 24問ベンチマーク生成完了: {OUTPUT_SPECS}")
    print(f"[OK] 校正ログ保存完了: {OUTPUT_RESOLUTION}")


if __name__ == "__main__":
    asyncio.run(build())
