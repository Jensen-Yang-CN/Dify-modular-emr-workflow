"""Validate modular EMR JSON templates (19 modules), Dify 80k limit, YML sync, and routing logic."""

import json
import os
import sys
import yaml

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TEMPLATES_DIR = os.path.join(ROOT, "templates")
WORKFLOW_FILES = [
    os.path.join(ROOT, "workflows", "病历模板生成（衍生测试版）.yml"),
    os.path.join(ROOT, "workflows", "通用模块化病历结构化提取工作流_v0.6.yml"),
]
DIFY_STRING_LIMIT = 80_000


def count_nodes(obj) -> int:
    count = 0
    if isinstance(obj, dict):
        if "field_type" in obj or "key" in obj:
            count += 1
        for k, v in obj.items():
            if k in ("fields", "sections", "items", "children", "subfields") and isinstance(v, (list, dict)):
                count += count_nodes(v)
            elif k == "conditional_branches" and isinstance(v, dict):
                for bv in v.values():
                    count += count_nodes(bv)
    elif isinstance(obj, list):
        for item in obj:
            count += count_nodes(item)
    return count


def main() -> int:
    json_files = []
    for sub in ("general", "specialty"):
        subdir = os.path.join(TEMPLATES_DIR, sub)
        for fn in sorted(os.listdir(subdir)):
            if fn.endswith(".json"):
                json_files.append((sub, fn, os.path.join(subdir, fn)))

    if len(json_files) != 19:
        print(f"[FAIL] Expected 19 templates (9 general + 10 specialty), found {len(json_files)}")
        return 1

    by_id = {}
    total_minified = 0
    total_nodes = 0
    print(f"{'Category':10s} | {'File':32s} | {'MinChars':8s} | {'Nodes':5s} | {'Status'}")
    print("-" * 80)
    for sub, fn, path in json_files:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        minified = json.dumps(data, ensure_ascii=False, separators=(",", ":"))
        mc = len(minified)
        nc = count_nodes(data)
        total_minified += mc
        total_nodes += nc
        status = "OK" if mc < DIFY_STRING_LIMIT else "OVER_LIMIT"
        print(f"{sub:10s} | {fn:32s} | {mc:8d} | {nc:5d} | {status}")
        if mc >= DIFY_STRING_LIMIT:
            return 1
        by_id[data["template_id"]] = (minified, data)

    print("-" * 80)
    print(f"Total 19 modules: {total_minified} minified chars, {total_nodes} schema nodes")

    for yml_path in WORKFLOW_FILES:
        with open(yml_path, "r", encoding="utf-8") as f:
            yml = yaml.safe_load(f)
        nodes = {n["id"]: n["data"] for n in yml["workflow"]["graph"]["nodes"]}
        code_ns = {}
        exec(nodes["1795000000003"]["code"], code_ns)
        embedded = code_ns["TEMPLATES"]

        if len(embedded) != 19:
            print(f"[FAIL] Expected 19 embedded templates in {os.path.basename(yml_path)}, got {len(embedded)}")
            return 1

        for var_key, raw in embedded.items():
            obj = json.loads(raw) if isinstance(raw, str) else raw
            tid = obj["template_id"]
            if tid not in by_id:
                print(f"[FAIL] Template {tid} ({var_key}) missing from templates/ directory")
                return 1
            if json.dumps(obj, ensure_ascii=False, separators=(",", ":")) != by_id[tid][0]:
                print(f"[FAIL] Template {tid} ({var_key}) out of sync with {os.path.basename(yml_path)}")
                return 1

        # Smoke test mutually exclusive personal_history_type routing & presets
        fn_main = code_ns["main"]
        for ptype, expected_id in [
            ("通用成人", "personal_history_general"),
            ("儿科与儿外科", "personal_history_pediatric"),
            ("新生儿", "personal_history_neonatal"),
            ("精神科", "personal_history_psychiatry"),
        ]:
            res = fn_main(template_preset="按下方单项启用", personal_history_type=ptype)
            metas = json.loads(res["selected_meta"])
            assert [m["template_id"] for m in metas] == [expected_id], f"Routing failed for {ptype}: {metas}"

        res_none = fn_main(template_preset="按下方单项启用", personal_history_type="不启用")
        assert json.loads(res_none["selected_meta"]) == [], "Expected empty selection when all disabled"

        res_neo = fn_main(template_preset="新生儿科入院通用")
        neo_ids = [m["template_id"] for m in json.loads(res_neo["selected_meta"])]
        assert "personal_history_neonatal" in neo_ids and "specialist_exam_neonatology_general" in neo_ids, neo_ids

    print("[PASS] All 19 JSON templates valid, <80,000 chars, 100% synced with both Dify YMLs, and routing verified.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
