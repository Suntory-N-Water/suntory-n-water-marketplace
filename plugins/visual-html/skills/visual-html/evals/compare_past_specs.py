#!/usr/bin/env python3
"""過去の spec を変更前と変更後のスクリプトで組み立て、終了コード、警告、本文の違いを出す。

使い方: python3 evals/compare_past_specs.py <変更前のスキルのディレクトリ> <出力先のディレクトリ>

出力先には old-*.html と new-*.html が残るので、見た目もブラウザで見比べられる。
"""

import difflib
import json
import re
import subprocess
import sys
from pathlib import Path

NEW_SKILL = Path(__file__).resolve().parent.parent
SPEC_ROOT = Path.home() / ".cache" / "visual-html"


def build(skill, spec, out):
    process = subprocess.run(
        [sys.executable, str(skill / "scripts" / "build_html.py"), str(spec), str(out)],
        capture_output=True,
        text=True,
    )
    warnings = [line for line in process.stderr.splitlines() if line]
    if process.returncode != 0:
        return process.returncode, warnings, []
    page = out.read_text(encoding="utf-8")
    page = re.sub(r"<(style|script)>.*?</\1>", "", page, flags=re.S)
    lines = re.sub(r"<[^>]+>", "\n", page).split("\n")
    return 0, warnings, [line.strip() for line in lines if line.strip()]


def main():
    if len(sys.argv) != 3:
        print(__doc__)
        return 1
    old_skill, out = Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve()
    if out == SPEC_ROOT.resolve() or SPEC_ROOT.resolve() in out.parents:
        # この配下に出力すると build_html.py がサーバーを起動し、過去の生成物と混ざる
        print(f"出力先は {SPEC_ROOT} の外にしてください")
        return 1
    out.mkdir(parents=True, exist_ok=True)
    for spec in sorted(SPEC_ROOT.glob("*.json")):
        if spec.name.startswith(".") or spec.name.endswith(".comments.json"):
            continue
        data = json.loads(spec.read_text(encoding="utf-8"))
        if not isinstance(data, dict) or "sections" not in data:
            continue
        old = build(old_skill, spec, out / f"old-{spec.stem}.html")
        new = build(NEW_SKILL, spec, out / f"new-{spec.stem}.html")
        same = "同じ" if old[2] == new[2] else "違う"
        print(
            f"{spec.stem}: 終了コード {old[0]}→{new[0]} / "
            f"警告 {len(old[1])}→{len(new[1])} / 本文 {same}"
        )
        for line in new[1]:
            if line not in old[1]:
                print(f"   新しい警告: {line}")
        for line in difflib.unified_diff(old[2], new[2], lineterm="", n=0):
            if line[:1] in "+-" and line[:3] not in ("+++", "---"):
                print(f"   {line[:200]}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
