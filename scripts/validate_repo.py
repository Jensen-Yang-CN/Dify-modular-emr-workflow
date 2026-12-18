"""Validate modular EMR JSON templates, Dify 80k character limit, and YML sync."""

import json
import os
import sys
import yaml

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TEMPLATES_DIR = os.path.join(ROOT, "templates")
DERIV_YML = os.path.join(ROOT, "workflows", "病历模板生成（衍生测试版）.yml")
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

    if len(json_files) != 16:
        print(f"[FAIL] Expected 16 templates, found {len(json_files)}")
        return 1

    by_id = {}
    total_minified = 0
    print(f"{'Category':10s} | {'File':28s} | {'MinChars':8s} | {'Nodes':5s} | {'Status'}")
    print("-" * 75)
    for sub, fn, path in json_files:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        minified = json.dumps(data, ensure_ascii=False, separators=(",", ":"))
        mc = len(minified)
        nc = count_nodes(data)
        total_minified += mc
        status = "OK" if mc < DIFY_STRING_LIMIT else "OVER_LIMIT"
        print(f"{sub:10s} | {fn:28s} | {mc:8d} | {nc:5d} | {status}")
        if mc >= DIFY_STRING_LIMIT:
            return 1
        by_id[data["template_id"]] = (minified, data)

    print("-" * 75)
    print(f"Total 16 modules minified chars: {total_minified}")

    with open(DERIV_YML, "r", encoding="utf-8") as f:
        yml = yaml.safe_load(f)
    nodes = {n["id"]: n["data"] for n in yml["workflow"]["graph"]["nodes"]}
    code_ns = {}
    exec(nodes["1795000000003"]["code"].split("def main(")[0], code_ns)
    embedded = code_ns["TEMPLATES"]

    if len(embedded) != 16:
        print(f"[FAIL] Expected 16 embedded templates in YML, got {len(embedded)}")
        return 1

    for var_key, raw in embedded.items():
        obj = json.loads(raw) if isinstance(raw, str) else raw
        tid = obj["template_id"]
        if tid not in by_id:
            print(f"[FAIL] Template {tid} ({var_key}) missing from templates/ directory")
            return 1
        if json.dumps(obj, ensure_ascii=False, separators=(",", ":")) != by_id[tid][0]:
            print(f"[FAIL] Template {tid} ({var_key}) out of sync with YML")
            return 1

    print("[PASS] All 16 JSON templates valid, under 80,000-char limit, and 100% synced with Dify YML.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
