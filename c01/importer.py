"""外部の倉頡データを C01 の CSV に変換する。

対応:
  - Jackchows/Cangjie5 の Cangjie5*.txt（「漢字<TAB>倉頡碼<TAB>標註」の形式）
  - rime の *.dict.yaml（「文字<TAB>コード<TAB>重み…」。五筆字形 wubi86 など）
  - fcitx5 の table 形式（「[数据]」のあとに「コード 文字」。嘸蝦米 boshiamy、大易 dayi3 など）
行の順がそのまま優先順位になる。1字より長い項目（詞）は飛ばす。
"""

from __future__ import annotations

import csv
import re
from pathlib import Path

_CODE = re.compile(r"^[a-z]+$")


def import_cangjie5_txt(src: Path, dst: Path, keep_z: bool = False) -> tuple[int, int]:
    """(書いた行数, 飛ばした行数) を返す。"""
    kept = skipped = 0
    dst.parent.mkdir(parents=True, exist_ok=True)
    with open(src, encoding="utf-8") as f, open(dst, "w", encoding="utf-8", newline="") as g:
        w = csv.writer(g, lineterminator="\n")
        g.write("# 文字,コード  （上の行ほど優先）。Cangjie5 (MIT License) から変換。LICENSE-Cangjie5.txt 参照\n")
        for line in f:
            line = line.rstrip("\n")
            parts = line.split("\t")
            if len(parts) < 2 or not parts[0] or not _CODE.match(parts[1]):
                skipped += 1
                continue
            text, code = parts[0], parts[1]
            if "z" in code and not keep_z:
                skipped += 1  # z で始まる兼容漢字・部首・記号などの特殊コードと、z を含む少数のコード（z は仮名への絞り込みキー）
                continue
            w.writerow([text, code])
            kept += 1
    return kept, skipped


def _write_head_csv(rows: list[tuple[str, str]], dst: Path, comment: str) -> None:
    dst.parent.mkdir(parents=True, exist_ok=True)
    with open(dst, "w", encoding="utf-8", newline="") as g:
        g.write(comment + "\n")
        csv.writer(g, lineterminator="\n").writerows(rows)


def _order(rows: list[tuple[str, str, float]]) -> list[tuple[str, str]]:
    """コードの順に、同じコードの中では重みの大きい順（同じなら元の順）に並べる。重複は除く。"""
    best: dict[tuple[str, str], float] = {}
    for text, code, weight in rows:
        key = (code, text)
        if key not in best or weight > best[key]:
            best[key] = weight
    first = {k: i for i, k in enumerate(best)}
    keys = sorted(best, key=lambda k: (k[0], -best[k], first[k]))
    return [(text, code) for code, text in keys]


def _ok_code(code: str, keep_z: bool) -> bool:
    return bool(code) and code.isascii() and (keep_z or "z" not in code)


def import_rime_dict(src: Path, dst: Path, keep_z: bool = True, comment: str = "") -> tuple[int, int]:
    """rime の *.dict.yaml（text, code, weight の列）から1字の項目だけを取り出す。(書いた行数, 飛ばした行数)"""
    rows: list[tuple[str, str, float]] = []
    skipped = 0
    columns = ["text", "code", "weight"]
    in_body = False
    in_columns = False
    with open(src, encoding="utf-8") as f:
        for raw in f:
            line = raw.rstrip("\n")
            if not in_body:
                if line.strip() == "...":
                    in_body = True
                elif line.startswith("columns:"):
                    in_columns, columns = True, []
                elif in_columns and line.lstrip().startswith("- "):
                    columns.append(line.lstrip()[2:].strip())
                elif in_columns and not line.startswith(" "):
                    in_columns = False
                continue
            if not line or line.startswith("#"):
                continue
            parts = line.split("\t")
            rec = dict(zip(columns, parts))
            text, code = rec.get("text", ""), rec.get("code", "")
            if len(text) != 1 or not _ok_code(code, keep_z):
                skipped += 1
                continue
            try:
                weight = float(rec.get("weight", "0") or 0)
            except ValueError:
                weight = 0.0
            rows.append((text, code, weight))
    out = _order(rows)
    _write_head_csv(out, dst, comment or "# 文字,コード  （コードの順、同じコードの中では重みの大きい順）。rime の dict.yaml から変換")
    return len(out), skipped


def import_fcitx_table(src: Path, dst: Path, keep_z: bool = True, comment: str = "") -> tuple[int, int]:
    """fcitx5 の table 形式（[数据] のあとに「コード 文字」）から1字の項目だけを取り出す。"""
    rows: list[tuple[str, str, float]] = []
    skipped = 0
    in_body = False
    with open(src, encoding="utf-8") as f:
        for raw in f:
            line = raw.rstrip("\n")
            if not in_body:
                in_body = line.strip() in ("[数据]", "[Data]", "[数據]")
                continue
            if not line or line.startswith("#"):
                continue
            parts = line.split()
            if len(parts) < 2:
                skipped += 1
                continue
            code, text = parts[0], parts[1]
            if len(text) != 1 or not _ok_code(code, keep_z):
                skipped += 1
                continue
            rows.append((text, code, 0.0))  # 表の順がそのまま優先順位
    out = _order(rows)
    _write_head_csv(out, dst, comment or "# 文字,コード  （コードの順、同じコードの中では表の順）。fcitx5 の table から変換")
    return len(out), skipped
