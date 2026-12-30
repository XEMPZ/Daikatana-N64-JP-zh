"""Verify the remaining 22 campaign Demo cutscenes directly on v3.4-candidate
so v3.4 itself holds complete 34/34 direct campaign cutscene coverage!
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, r"X:\N64_PROJECT\zh_qa_v32")
sys.path.insert(0, r"X:\N64_PROJECT\zh_build")
import run_all_stages_qa as rqa
import run_v32_regression as r32

V34_PATH = Path(r"X:\N64_PROJECT\zh_qa_v34\candidate_v34\Daikatana_JP_zh_v3.4_candidate.z64")
QA_DIR = Path(r"X:\N64_PROJECT\zh_qa_v34")
REG_SHOTS = QA_DIR / "reg_shots"
rqa.QA_DIR = QA_DIR
rqa.OUT_DIR = REG_SHOTS

ALREADY = {0, 1, 8, 13, 16, 19, 24, 25, 29, 31, 32, 33}
REMAINING = [i for i in range(34) if i not in ALREADY]


def main():
    REG_SHOTS.mkdir(parents=True, exist_ok=True)
    base = V34_PATH.read_bytes()
    results = []
    pngs = []
    print(f"=== Direct v3.4 check on remaining {len(REMAINING)} campaign Demos ===", flush=True)
    for did in REMAINING:
        r = rqa.run_shot(f"v34r_demo_{did:02d}", r32.make_demo_rom(base, did), "500", timeout=35)
        results.append({"demo_id": did, **r})
        if r["metrics"]:
            pngs.append(REG_SHOTS / r["metrics"][0][0])
    rqa.make_grid(pngs, QA_DIR / "v34_remaining22_demos_grid.png", cols=6)
    ok_cnt = sum(1 for x in results if x["ok"] and x["metrics"] and x["metrics"][0][1] > 3.0)
    (QA_DIR / "v34_remaining22_demos.json").write_text(json.dumps({
        "rom": str(V34_PATH), "remaining_pass": f"{ok_cnt}/{len(REMAINING)}", "demos": results
    }, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"[DONE] v3.4 remaining demos: {ok_cnt}/{len(REMAINING)}", flush=True)


if __name__ == "__main__":
    main()
