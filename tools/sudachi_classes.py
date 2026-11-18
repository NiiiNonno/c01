"""Sudachi の raw 辞書から、表記の型（甲乙丙）と品詞の種別で分けた compound のリストを書き出す。

    python tools/sudachi_classes.py raw/sudachi/20261015/small_lex.csv c01/data/compound/sudachi --size small

表記の型（丁は出さない）:
  甲 a … 全部が漢字
  乙 b … 漢字で始まり、漢字以外を含む（仮名・ー）
  丙 c … 漢字以外で始まり、漢字を含む
  丁   … 漢字を含まない（出さない）
  漢字には 々 〆 ヶ を含める。仮名・ー・漢字以外の字（英数字・記号）を含む語は除く。

品詞の種別（A 単位だけ。B・C 単位は A 単位の連なりで打てる）:
  体 … 名詞-普通名詞（副詞可能を含む）
  固 … 名詞-固有名詞
  用 … 動詞・形容詞・助動詞の、終止形で見出しが辞書形と同じもの
  副 … 副詞・連体詞・接続詞・感動詞・代名詞・形状詞（活用しない詞）

出力: 型ごとに2つ。固だけの {a,b,c}p-<size>.txt と、体・副・用の {a,b,c}-<size>.txt。
  体・副・固は [@]（あとに首辞が続けられる）、用は [!]（続けられない）。
  用のうち、現代語の動詞・形容詞は、語幹と活用の語群で書く（去(る)、見(る#一段)、高(い)）。
  語群の定義は、それを使うファイルごとに、先頭に置く。語群の名前は、五段・形容詞・その他と区別できるものは # を付けず、
  区別が要るもの（る#一段、る#カ変）にだけ半角の # を付ける。文語・助動詞などは、辞書形のまま書く。
  1つの語が体・副と用の両方なら、両方に書く。字数（辞書形の字数）の少ない順（1字が先）、同じ字数では [@] が先で、辞書のコストの低い順。
"""

from __future__ import annotations

import argparse
import csv
import re
import sys
from pathlib import Path

KANJI = "一-鿿㐀-䶿\U00020000-\U0002ffff々〆ヶ"
KANA = "ぁ-ゖァ-ヺー"
KANJI_RE = re.compile(f"[{KANJI}]")
ALL_OK = re.compile(f"^[{KANJI}{KANA}]+$")

TAI = {("名詞", "普通名詞")}
KO = {("名詞", "固有名詞")}
YO_POS = {"動詞", "形容詞", "助動詞"}
FUKU_POS = {"副詞", "連体詞", "接続詞", "感動詞", "代名詞", "形状詞"}

CLASS_NAMES = {"a": "甲", "b": "乙", "c": "丙"}

# 活用の語群（verbs.txt・adjectives.txt と同じ定義。語幹のあとに付く形）。名前は # を付けずに区別できるものにはなし
GROUPS = {
    "く": "かきくけこい",
    "ぐ": "がぎぐげごい",
    "す": "さしすせそ",
    "つ": "たちつてとっ",
    "ぬ": "なにぬねのん",
    "ぶ": "ばびぶべぼん",
    "む": "まみむめもん",
    "る": "らりるれろっ",
    "う": "わいうえおっ",
    "る#一段": ["", "る", "れ", "ろ", "よ"],
    "る#カ変": ["", "る", "れ", "い"],
    "する": ["し", "さ", "せ", "す", "する", "すれ", "しろ", "せよ"],
    "ずる": ["じ", "ぜ", "ず", "ずる", "ずれ", "じろ", "ぜよ", "じる"],
    "い": ["い", "かっ", "く", "けれ", "かろ", "さ"],
}
GODAN_END = {"く", "ぐ", "す", "つ", "ぬ", "ぶ", "む", "る", "う"}

HEADER = """\
; Sudachi 辞書（WorksApplications/SudachiDict、Apache License 2.0）から、{what}を取り出したもの。
; 元データ: {src} （{n} 件）。UniDic（BSD / GPL / LGPL）、NEologd などに由来する語を含む。
; 型: {cls}。{cls_def}
; 品詞: {pos}
; 生成: tools/sudachi_classes.py。手で直さず、生成し直すこと。
; 活用語は、語幹と活用の語群で書く（先頭に、使う語群の定義がある）。
; 字数（辞書形の字数）の少ない順（1字が先）。字数ごとに、あとに首辞が続けられる（[@]）ものを先に並べる。

"""

CLS_DEF = {
    "a": "全部が漢字",
    "b": "漢字で始まり、漢字以外（仮名・ー）を含む",
    "c": "漢字以外（仮名・ー）で始まり、漢字を含む",
}


def classify(word: str) -> str | None:
    """甲 a / 乙 b / 丙 c。丁（漢字を含まない）・使えない字を含む語は None。"""
    if not ALL_OK.match(word) or not KANJI_RE.search(word):
        return None
    if all(KANJI_RE.match(ch) for ch in word):
        return "a"
    return "b" if KANJI_RE.match(word[0]) else "c"


def conjugate(word: str, pos1: str, conj: str) -> tuple[str, str | None]:
    """用の項目の書き方。(項目, 使う語群の名前)。語群を使えなければ、辞書形のまま（語群なし）。"""
    stem, end = word[:-1], word[-1:]
    if not stem or conj.startswith("文語") or pos1 == "助動詞":
        return word, None
    if pos1 == "形容詞":
        return (f"{stem}(い)", "い") if conj == "形容詞" and end == "い" else (word, None)
    if conj.startswith("五段-"):
        return (f"{stem}({end})", end) if end in GODAN_END else (word, None)
    if conj.startswith(("上一段-", "下一段-")):
        return (f"{stem}(る#一段)", "る#一段") if end == "る" else (word, None)
    if conj == "サ行変格":
        if word.endswith("する"):
            return f"{word[:-2]}(する)", "する"
        if word.endswith("ずる"):
            return f"{word[:-2]}(ずる)", "ずる"
        return word, None
    if conj == "カ行変格":
        return (f"{stem}(る#カ変)", "る#カ変") if word.endswith("来る") else (word, None)
    return word, None


def kind_of(r: list[str], word: str) -> tuple[str, str, str | None] | None:
    """(種別, 項目, 語群)。種別は 体 / 固 / 用 / 副。対象外は None。"""
    pos1, pos2 = r[5], r[6]
    if (pos1, pos2) in TAI:
        return "体", word, None
    if (pos1, pos2) in KO:
        return "固", word, None
    if pos1 in YO_POS:
        # 終止形で、見出しが辞書形と同じもの
        if r[10].startswith("終止形") and r[13] in ("", word):
            item, group = conjugate(word, pos1, r[9])
            return "用", item, group
        return None
    if pos1 in FUKU_POS:
        return "副", word, None
    return None


def extract(src: Path) -> dict[str, dict[str, dict[str, tuple[int, str, str | None]]]]:
    """{型: {語: {種別: (最小コスト, 項目, 語群)}}}"""
    out: dict[str, dict[str, dict[str, tuple[int, str, str | None]]]] = {"a": {}, "b": {}, "c": {}}
    with open(src, encoding="utf-8", newline="") as f:
        reader = csv.reader(f)
        next(reader)
        for r in reader:
            if len(r) < 16 or r[14] or r[15]:
                continue  # B・C 単位
            word = r[4] or r[0]
            cls = classify(word) if word else None
            if cls is None:
                continue
            got = kind_of(r, word)
            if got is None:
                continue
            kind, item, group = got
            cost = int(r[3])
            kinds = out[cls].setdefault(word, {})
            if kind not in kinds or cost < kinds[kind][0]:
                kinds[kind] = (cost, item, group)
    return out


def group_text(names: list[str]) -> str:
    """使った語群の定義。名前は GROUPS の順。"""
    text = ""
    for name, members in GROUPS.items():
        if name in names:
            ms = list(members) if isinstance(members, str) else members
            text += f"[{name}]\n" + "\n".join(m if m else "()" for m in ms) + "\n\n"
    return text


def write(dst_dir: Path, cls: str, size: str, proper: bool, words: dict[str, dict[str, tuple]], src: Path) -> str:
    # (字数, 印, コスト, 項目)
    items: list[tuple[int, str, int, str]] = []
    used: set[str] = set()
    for word, kinds in words.items():
        if proper:
            if "固" in kinds:
                items.append((len(word), "@", kinds["固"][0], word))
            continue
        at = [kinds[k][0] for k in ("体", "副") if k in kinds]
        if at:
            items.append((len(word), "@", min(at), word))
        if "用" in kinds:
            cost, item, group = kinds["用"]
            items.append((len(word), "!", cost, item))
            if group:
                used.add(group)
    labels = {"@": "固" if proper else "体副", "!": "用"}
    by_len: dict[int, dict[str, list[tuple[int, str]]]] = {}
    for length, mark, cost, item in items:
        by_len.setdefault(length, {"@": [], "!": []})[mark].append((cost, item))
    body = ""
    for length in sorted(by_len):
        for mark in ("@", "!"):
            ws = [w for _, w in sorted(by_len[length][mark], key=lambda x: x[0])]
            if ws:
                body += f"[{mark}{labels[mark]}{length}字]\n" + "\n".join(ws) + "\n\n"
    pos = (
        "名詞-固有名詞（固。[@]）"
        if proper
        else "名詞-普通名詞（体。[@]）／副詞・連体詞・接続詞・感動詞・代名詞・形状詞（副。[@]）／動詞・形容詞・助動詞（用。[!]）"
    )
    head = HEADER.format(
        what="固有名詞" if proper else "普通名詞・活用しない詞・活用する詞",
        src=src.name, n=len(items), cls=f"{CLASS_NAMES[cls]}類（{cls}）", cls_def=CLS_DEF[cls], pos=pos,
    )
    path = dst_dir / f"{cls}{'p' if proper else ''}-{size}.txt"
    path.write_text(head + group_text(sorted(used)) + body.rstrip("\n") + "\n", encoding="utf-8")
    return f"{path.name}: {len(items)} 件"


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("src", type=Path, help="small_lex.csv など")
    p.add_argument("dst", type=Path, help="書き出すフォルダ（data/compound/sudachi）")
    p.add_argument("--size", default="small", help="ファイル名につける版（small / core / notcore）")
    a = p.parse_args(argv)
    a.dst.mkdir(parents=True, exist_ok=True)
    data = extract(a.src)
    for cls in "abc":
        for proper in (False, True):
            print(write(a.dst, cls, a.size, proper, data[cls], a.src))
    return 0


if __name__ == "__main__":
    sys.exit(main())
