"""Sudachi の raw 辞書（small_lex.csv など）から、漢語の熟語だけを compound の形式で書き出す。

    python tools/sudachi_jukugo.py raw/sudachi/20261015/small_lex.csv c01/data/compound/sudachi/jukugo-small.txt

対象: A 単位（SplitA・SplitB が空）で、2字以上、全部が漢字、品詞が
  名詞-普通名詞 / 形状詞 / 副詞 / 接続詞 / 代名詞 / 感動詞
（固有名詞・数詞・接辞・動詞・形容詞の語幹は除く。活用するものは verbs.txt の領分）。
B・C 単位は A 単位の連なり（首辞を並べたもの）で打てるので入れない。

--names を付けると、除いた側の固有名詞（名詞-固有名詞。人名・地名など）だけを、同じ条件で書き出す。
"""

from __future__ import annotations

import argparse
import csv
import re
import sys
from pathlib import Path

KANJI = re.compile("^[一-鿿㐀-䶿\U00020000-\U0002ffff々〆ヶ]+$")
POS_OK = {
    ("名詞", "普通名詞"),
    ("形状詞", "一般"),
    ("形状詞", "タリ"),
    ("副詞", "*"),
    ("接続詞", "*"),
    ("代名詞", "*"),
    ("感動詞", "一般"),
}

HEADER = """\
; Sudachi 辞書（WorksApplications/SudachiDict、Apache License 2.0）から、漢語の熟語だけを取り出したもの。
; 元データ: {src} （{n} 件）。UniDic（BSD / GPL / LGPL）などに由来する語を含む。
; 条件: A 単位、2字以上、全部が漢字、品詞が 普通名詞・形状詞・副詞・接続詞・代名詞・感動詞。
; 生成: tools/sudachi_jukugo.py。手で直さず、生成し直すこと。
; どれも、あとに首辞が続けられる（[@]）。

"""

NAME_HEADER = """\
; Sudachi 辞書（WorksApplications/SudachiDict、Apache License 2.0）から、固有名詞（人名・地名など）だけを取り出したもの。
; 元データ: {src} （{n} 件）。UniDic（BSD / GPL / LGPL）、NEologd などに由来する語を含む。
; 条件: A 単位、2字以上、全部が漢字、品詞が 名詞-固有名詞。細分類（人名・地名・一般）ごとに節を分けた。
; 生成: tools/sudachi_jukugo.py --names。手で直さず、生成し直すこと。
; どれも、あとに首辞が続けられる（[@]）。

"""


def extract(src: Path, names: bool = False) -> list[tuple[str, str]]:
    """[(区分, 語)]。区分は、通常は "熟語"、--names のときは固有名詞の細分類（人名・地名・一般）。"""
    rows: list[tuple[int, str, str]] = []
    with open(src, encoding="utf-8", newline="") as f:
        reader = csv.reader(f)
        next(reader)  # 見出し行
        for r in reader:
            if len(r) < 16 or r[14] or r[15]:
                continue  # B・C 単位
            if names:
                if (r[5], r[6]) != ("名詞", "固有名詞"):
                    continue
            elif (r[5], r[6]) not in POS_OK:
                continue
            word = r[4] or r[0]
            if len(word) < 2 or not KANJI.match(word):
                continue
            rows.append((int(r[3]), word, r[7] if names else "熟語"))
    rows.sort(key=lambda x: x[0])  # コストの低い順（同じ打鍵列のとき、前の行が先に出る）
    seen: set[str] = set()
    out = []
    for _, w, kind in rows:
        if w not in seen:
            seen.add(w)
            out.append((kind, w))
    return out


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("src", type=Path, help="small_lex.csv / core_lex.csv / notcore_lex.csv")
    p.add_argument("dst", type=Path)
    p.add_argument("--names", action="store_true", help="熟語ではなく、固有名詞（人名・地名など）を書き出す")
    a = p.parse_args(argv)
    items = extract(a.src, a.names)
    kinds: dict[str, list[str]] = {}
    for kind, w in items:
        kinds.setdefault(kind, []).append(w)
    head = (NAME_HEADER if a.names else HEADER).format(src=a.src.name, n=len(items))
    body = "".join(f"[@{k}]\n" + "\n".join(ws) + "\n\n" for k, ws in kinds.items())
    a.dst.parent.mkdir(parents=True, exist_ok=True)
    a.dst.write_text(head + body.rstrip("\n") + "\n", encoding="utf-8")
    print(f"{len(items)} 件 → {a.dst}  " + "、".join(f"{k} {len(ws)}" for k, ws in kinds.items()))
    return 0


if __name__ == "__main__":
    sys.exit(main())
