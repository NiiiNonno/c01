"""pure 用の表のうち、規則から作るもの（ハングル、アイヌ語仮名）を c01/data/pure/ に書き出す。

    python tools/gen_pure_scripts.py

どちらも「音節 + 終わりの子音」を持つ文字体系なので、終わりの子音のあとに母音が続くとき（hana → ha + na）を、
読み取りの前方一致（長い入力が先）で扱えるよう、「あとに母音が続く」形の項目（先読み）を併せて作る。
  例: キー hana → 出力 ハ…ではなく 하（残す入力 na）。キー han は、そのあとに母音が続かないときだけ 한 になる。
"""

from __future__ import annotations

import csv
from pathlib import Path

DATA = Path(__file__).resolve().parent.parent / "c01" / "data"
OUT = DATA / "pure"
OUT_TAIL = DATA / "tail"


def write(name: str, header: list[str], rows: list[tuple[str, str, str]], where: Path = OUT) -> None:
    with open(where / name, "w", encoding="utf-8", newline="") as f:
        for h in header:
            f.write(f"# {h}\n")
        w = csv.writer(f, lineterminator="\n")
        seen = set()
        for key, out, nxt in rows:
            if key in seen:
                raise SystemExit(f"{name}: 入力 {key!r} が重複")
            seen.add(key)
            w.writerow([key, out, nxt] if nxt else [key, out])
    print(f"{len(rows)} 件 → {where / name}")


# ---- ハングル（国語のローマ字表記法 ＝ 文字ごとの翻字） ----------------------------------

INITIALS = [
    ("g", 0), ("kk", 1), ("n", 2), ("d", 3), ("tt", 4), ("r", 5), ("m", 6), ("b", 7), ("pp", 8),
    ("s", 9), ("ss", 10), ("", 11), ("j", 12), ("jj", 13), ("ch", 14), ("k", 15), ("t", 16), ("p", 17), ("h", 18),
]
VOWELS_H = [
    ("a", 0), ("ae", 1), ("ya", 2), ("yae", 3), ("eo", 4), ("e", 5), ("yeo", 6), ("ye", 7), ("o", 8),
    ("wa", 9), ("wae", 10), ("oe", 11), ("yo", 12), ("u", 13), ("wo", 14), ("we", 15), ("wi", 16),
    ("yu", 17), ("eu", 18), ("ui", 19), ("i", 20),
]
FINALS = [
    ("g", 1), ("kk", 2), ("gs", 3), ("n", 4), ("nj", 5), ("nh", 6), ("d", 7), ("l", 8), ("lg", 9), ("lm", 10),
    ("lb", 11), ("ls", 12), ("lt", 13), ("lp", 14), ("lh", 15), ("m", 16), ("b", 17), ("bs", 18), ("s", 19),
    ("ss", 20), ("ng", 21), ("j", 22), ("ch", 23), ("k", 24), ("t", 25), ("p", 26), ("h", 27),
]
VOWEL_STARTS = "aeiouwy"  # 母音の綴りの最初の字
# 終わりの子音で、そのまま次の音節の頭の子音にもなる綴り（l は終わり専用、r は頭専用なので先読みは要らない）
INITIAL_LETTERS = {k for k, _ in INITIALS if k}


def syl(i: int, v: int, t: int) -> str:
    return chr(0xAC00 + (i * 21 + v) * 28 + t)


def hangul_rows() -> list[tuple[str, str, str]]:
    rows: list[tuple[str, str, str]] = []
    for il, i in INITIALS:
        for vl, v in VOWELS_H:
            base = il + vl
            rows.append((base, syl(i, v, 0), ""))
            rows.append((base + "'", syl(i, v, 0), ""))  # ' で音節の切れ目を明示（e'o = 에오）
            for fl, t in FINALS:
                key = base + fl
                rows.append((key, syl(i, v, t), ""))
                rows.append((key + "'", syl(i, v, t), ""))  # han'ga ではなく hang'a = 항아 のため
                # 終わりの子音のあとに母音が続くときは、その子音は次の音節の頭になる（hana = ha + na）
                if fl == "ng":
                    # ng のあとに母音: 항아 ではなく 한 + 가（hanga = han + ga）。항아 は hang'a
                    for s in VOWEL_STARTS:
                        rows.append((key + s, syl(i, v, 4), "g" + s))
                    continue
                if fl == "l":
                    continue  # l は終わりだけに使う（頭は r）
                # 後ろの1〜2字が頭の子音になれるものを切り分ける
                if fl in INITIAL_LETTERS:
                    for s in VOWEL_STARTS:
                        rows.append((key + s, syl(i, v, 0), fl + s))
                else:
                    # 二重の終わり（gs nj nh lg lm lb ls lt lp lh bs）: 前の1字は終わりのまま、後ろの字が次の頭になる
                    first, second = fl[0], fl[1:]
                    if second in INITIAL_LETTERS:
                        fin = dict(FINALS)[first]
                        for s in VOWEL_STARTS:
                            rows.append((key + s, syl(i, v, fin), second + s))
    return rows


# ---- ハングル（두벌식 ＝ 2ボル式の配列） ----------------------------------------------

# 頭の子音（19）と、キー（Shift つきは大文字）
D_INITIALS = [
    ("r", 0), ("R", 1), ("s", 2), ("e", 3), ("E", 4), ("f", 5), ("a", 6), ("q", 7), ("Q", 8), ("t", 9),
    ("T", 10), ("d", 11), ("w", 12), ("W", 13), ("c", 14), ("z", 15), ("x", 16), ("v", 17), ("g", 18),
]
# 母音（21）。ㅘㅙㅚㅝㅞㅟㅢ は2キー
D_VOWELS = [
    ("k", 0), ("o", 1), ("i", 2), ("O", 3), ("j", 4), ("p", 5), ("u", 6), ("P", 7), ("h", 8), ("hk", 9),
    ("ho", 10), ("hl", 11), ("y", 12), ("n", 13), ("nj", 14), ("np", 15), ("nl", 16), ("b", 17), ("m", 18),
    ("ml", 19), ("l", 20),
]
# 終わりの子音（27）。二重のものは2キー
D_FINALS = [
    ("r", 1), ("R", 2), ("rt", 3), ("s", 4), ("sw", 5), ("sg", 6), ("e", 7), ("f", 8), ("fr", 9), ("fa", 10),
    ("fq", 11), ("ft", 12), ("fx", 13), ("fv", 14), ("fg", 15), ("a", 16), ("q", 17), ("qt", 18), ("t", 19),
    ("T", 20), ("d", 21), ("w", 22), ("c", 23), ("z", 24), ("x", 25), ("v", 26), ("g", 27),
]
D_VOWEL_KEYS = "yuiophjklbnmOP"  # 母音のキー（子音のキーと重ならない）
COMPAT_CONS = "ㄱㄲㄴㄷㄸㄹㅁㅂㅃㅅㅆㅇㅈㅉㅊㅋㅌㅍㅎ"  # 頭の子音の順
COMPAT_VOWS = "ㅏㅐㅑㅒㅓㅔㅕㅖㅗㅘㅙㅚㅛㅜㅝㅞㅟㅠㅡㅢㅣ"  # 母音の順


def dubeolsik_rows(standalone: bool = True) -> list[tuple[str, str, str]]:
    rows: list[tuple[str, str, str]] = []
    finals = dict(D_FINALS)
    for ik, i in D_INITIALS:
        for vk, v in D_VOWELS:
            base = ik + vk
            rows.append((base, syl(i, v, 0), ""))
            for fk, t in D_FINALS:
                rows.append((base + fk, syl(i, v, t), ""))
                # 母音が続くときは、終わりの最後の子音が次の音節の頭になる（gkdk = 하아、gkddk = 항아）
                head, last = fk[:-1], fk[-1]
                out = syl(i, v, finals[head]) if head else syl(i, v, 0)
                for nv in D_VOWEL_KEYS:
                    rows.append((base + fk + nv, out, last + nv))
    if standalone:
        # 単独の子音・母音（組み立てられなかったものは、互換字母のまま）
        for ik, i in D_INITIALS:
            rows.append((ik, COMPAT_CONS[i], ""))
        for vk, v in D_VOWELS:
            rows.append((vk, COMPAT_VOWS[v], ""))
    return rows


# ---- アイヌ語仮名（アイヌ語のローマ字 → 片仮名） -------------------------------------

AINU_V = "aiueo"
AINU_SYL = {
    "": "アイウエオ", "k": "カキクケコ", "s": "サシスセソ", "n": "ナニヌネノ", "h": "ハヒフヘホ", "m": "マミムメモ",
    "p": "パピプペポ", "r": "ラリルレロ",
}
AINU_EXTRA = {
    "ta": "タ", "ti": "ティ", "tu": "ト゚", "te": "テ", "to": "ト",
    "ca": "チャ", "ci": "チ", "cu": "チュ", "ce": "チェ", "co": "チョ",
    "ya": "ヤ", "yi": "イ", "yu": "ユ", "ye": "イェ", "yo": "ヨ",
    "wa": "ワ", "wi": "ウィ", "wu": "ウ", "we": "ウェ", "wo": "ウォ",
}
# 終わりの子音（閉音節）: 子音 → 母音ごとの小書き仮名
AINU_CODA = {
    "k": dict.fromkeys(AINU_V, "ㇰ"),
    "s": {"a": "ㇱ", "i": "ㇱ", "u": "ㇲ", "e": "ㇱ", "o": "ㇱ"},
    "t": dict.fromkeys(AINU_V, "ㇳ"),
    "p": dict.fromkeys(AINU_V, "ㇷ゚"),
    "m": dict.fromkeys(AINU_V, "ㇺ"),
    "n": dict.fromkeys(AINU_V, "ㇴ"),
    "r": dict(zip(AINU_V, "ㇻㇼㇽㇾㇿ")),
    "h": dict(zip(AINU_V, "ㇵㇶㇷㇸㇹ")),
}


def ainu_rows() -> list[tuple[str, str, str]]:
    sylls: dict[str, str] = {}
    for onset, kana in AINU_SYL.items():
        for v, k in zip(AINU_V, kana):
            sylls[onset + v] = k
    sylls.update(AINU_EXTRA)
    rows: list[tuple[str, str, str]] = [(k, v, "") for k, v in sylls.items()]
    rows += [("y", "イ", ""), ("w", "ウ", "")]  # ay・aw などの y・w は、そのまま イ・ウ
    for s, kana in sylls.items():
        v = s[-1]
        for c, per_vowel in AINU_CODA.items():
            coda = per_vowel[v]
            rows.append((s + c, kana + coda, ""))
            # 子音のあとに母音が続くときは、その子音は次の音節の頭（akor は ア コㇿ、aka は ア カ）
            for nv in AINU_V:
                rows.append((s + c + nv, kana, c + nv))
    return rows


def main() -> None:
    write(
        "hangul-romaja.csv",
        [
            "pure 用のハングル表。国語のローマ字表記法（文字ごとの翻字）で、音節を直接打つ。入力,出力,出力後に残す入力",
            "頭 g kk n d tt r m b pp s ss (なし) j jj ch k t p h / 母音 a ae ya yae eo e yeo ye o wa wae oe yo u wo we wi yu eu ui i",
            "終わり g kk gs n nj nh d l lg lm lb ls lt lp lh m b bs s ss ng j ch k t p h（ㄹ は 頭 r・終わり l）",
            "終わりの子音のあとに母音が続くと、その子音は次の音節の頭になる（hana = 하나、hanga = 한가、hanja = 한자）。",
            "終わりにしたい／音節を切りたいときは ' を打つ（hang'a = 항아、e'o = 에오、hangug'eo = 한국어）。",
            "tools/gen_pure_scripts.py で作った。手で直さず、作り直すこと。",
        ],
        hangul_rows(),
    )
    write(
        "hangul-dubeolsik.csv",
        [
            "pure 用のハングル表（두벌식 ＝ 2ボル式の配列）。キーを打つとおりに音節ができる。入力,出力,出力後に残す入力",
            "子音 q=ㅂ w=ㅈ e=ㄷ r=ㄱ t=ㅅ a=ㅁ s=ㄴ d=ㅇ f=ㄹ g=ㅎ z=ㅋ x=ㅌ c=ㅊ v=ㅍ / Shift: Q=ㅃ W=ㅉ E=ㄸ R=ㄲ T=ㅆ",
            "母音 y=ㅛ u=ㅕ i=ㅑ o=ㅐ p=ㅔ h=ㅗ j=ㅓ k=ㅏ l=ㅣ b=ㅠ n=ㅜ m=ㅡ / Shift: O=ㅒ P=ㅖ / ㅘ=hk ㅙ=ho ㅚ=hl ㅝ=nj ㅞ=np ㅟ=nl ㅢ=ml",
            "母音が続くと、終わりの子音は次の音節の頭になる（gkdk = 하아、gkddk = 항아）。組み立てられないキーは、互換字母のまま。",
            "tools/gen_pure_scripts.py で作った。手で直さず、作り直すこと。",
        ],
        dubeolsik_rows(),
    )
    # 尾辞（tail）用は、首辞のあとに単独の字母が付いても意味がないので、互換字母の項目を持たない
    write(
        "hangul-dubeolsik.csv",
        [
            "tail 用のハングル表（두벌식 ＝ 2ボル式の配列）。キーを打つとおりに音節ができる。入力,出力,出力後に残す入力",
            "子音 q=ㅂ w=ㅈ e=ㄷ r=ㄱ t=ㅅ a=ㅁ s=ㄴ d=ㅇ f=ㄹ g=ㅎ z=ㅋ x=ㅌ c=ㅊ v=ㅍ / Shift: Q=ㅃ W=ㅉ E=ㄸ R=ㄲ T=ㅆ",
            "母音 y=ㅛ u=ㅕ i=ㅑ o=ㅐ p=ㅔ h=ㅗ j=ㅓ k=ㅏ l=ㅣ b=ㅠ n=ㅜ m=ㅡ / Shift: O=ㅒ P=ㅖ / ㅘ=hk ㅙ=ho ㅚ=hl ㅝ=nj ㅞ=np ㅟ=nl ㅢ=ml",
            "母音が続くと、終わりの子音は次の音節の頭になる（gkdk = 하아、gkddk = 항아）。**組み立てられないキーは、互換字母とはならない**。",
            "tools/gen_pure_scripts.py で作った。手で直さず、作り直すこと。",
        ],
        dubeolsik_rows(standalone=False),
        OUT_TAIL,
    )
    write(
        "ainu.csv",
        [
            "pure 用のアイヌ語仮名表。アイヌ語のローマ字（a c e h i k m n o p r s t u w y）から、小書きの片仮名を含む表記へ。入力,出力,出力後に残す入力",
            "終わりの子音: k ㇰ / s ㇱ（u のあとは ㇲ）/ t ㇳ / p ㇷ゚ / m ㇺ / n ㇴ / r ㇻㇼㇽㇾㇿ / h ㇵㇶㇷㇸㇹ（母音に合わせる）。y・w はそのまま イ・ウ",
            "tu = ト゚（U+30C8 U+309A）、ce = チェ。子音のあとに母音が続くと、その子音は次の音節の頭になる（aka = アカ、akor = アコㇿ）。",
            "tools/gen_pure_scripts.py で作った。手で直さず、作り直すこと。",
        ],
        ainu_rows(),
    )


if __name__ == "__main__":
    main()
