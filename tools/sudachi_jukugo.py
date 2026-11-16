"""Sudachi の raw 辞書（small_lex.csv など）から、漢語の熟語だけを compound の形式で書き出す。

    python tools/sudachi_jukugo.py raw/sudachi/20261015/small_lex.csv c01/data/compound/sudachi/jukugo-small.txt

対象: A 単位（SplitA・SplitB が空）で、2字以上、全部が漢字、品詞が
  名詞-普通名詞 / 形状詞 / 副詞 / 接続詞 / 代名詞 / 感動詞
（固有名詞・数詞・接辞・動詞・形容詞の語幹は除く。活用するものは verbs.txt の領分）。
B・C 単位は A 単位の連なり（首辞を並べたもの）で打てるので入れない。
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

[@熟語]
"""


def extract(src: Path) -> list[str]:
    rows: list[tuple[int, str]] = []
    with open(src, encoding="utf-8", newline="") as f:
        reader = csv.reader(f)
        next(reader)  # 見出し行
        for r in reader:
            if len(r) < 16 or r[14] or r[15]:
                continue  # B・C 単位
            if (r[5], r[6]) not in POS_OK:
                continue
            word = r[4] or r[0]
            if len(word) < 2 or not KANJI.match(word):
                continue
            rows.append((int(r[3]), word))
    rows.sort(key=lambda x: x[0])  # コストの低い順（同じ打鍵列のとき、前の行が先に出る）
    seen: set[str] = set()
    out = []
    for _, w in rows:
        if w not in seen:
            seen.add(w)
            out.append(w)
    return out


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("src", type=Path, help="small_lex.csv / core_lex.csv / notcore_lex.csv")
    p.add_argument("dst", type=Path)
    a = p.parse_args(argv)
    words = extract(a.src)
    a.dst.parent.mkdir(parents=True, exist_ok=True)
    a.dst.write_text(HEADER.format(src=a.src.name, n=len(words)) + "\n".join(words) + "\n", encoding="utf-8")
    print(f"{len(words)} 件 → {a.dst}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
