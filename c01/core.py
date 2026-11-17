"""打鍵列の解釈（バッファ → 候補）。ibus には依存しない。

考え方: どの打鍵列も「首辞*尾辞?」として読む。首辞は 0 個以上、尾辞は 0 個か 1 つ。

  首辞 = head の字（倉頡）／ compound の項目（熟語・送り仮名・首辞となる仮名）
  尾辞 = tail の仮名表で最後まで読める仮名の連なり。tail に表が複数あれば、表ごとに別々に（混ぜずに）読み、並行して候補にする

候補は、首辞の数が少ないものから順に並ぶ。首辞が 0 個（全体が尾辞＝平仮名）なら、いつも先頭になる。
同じ数の中では、前から貪欲に、首辞に使う打鍵の長さが長いものが先。同じ長さなら compound、head の順。
同じ並びの中では、表に書いてある順。

最後に、pure（単独で構成するもの。片仮名など）が、最も低い優先度で並ぶ。
pure は、他の解釈と並行して、いつも変換される。無変換キー（設定の pure_keys）は、候補を出さずに pure を選んで確定する
（pure_choices。押すたびに次の pure の表に替わり、続けて数字キーで表の番号（0 から）を選べる。読めない文字は打ったまま残す。session.py）。
"""

from __future__ import annotations

from enum import Enum

from .kana import parse_kana, parse_kana_loose
from .tables import Compiled

__all__ = ["Mode", "MODE_ORDER", "MODE_LABELS", "Interpreter", "parse_kana"]

BOUNDARY_KEY = "'"  # 首辞の切れ目を明示するキー（首辞はこれをまたげない）
MAX_HEADS = 6  # 1つのストロークに並べる首辞の最大数
MAX_CANDIDATES = 200  # 首辞による候補の最大数


class Mode(str, Enum):
    DIRECT = "direct"
    KANJI = "kanji"
    HANWA = "hanwa"


MODE_ORDER = [Mode.DIRECT, Mode.KANJI, Mode.HANWA]

MODE_LABELS = {
    Mode.DIRECT: "直",
    Mode.KANJI: "漢",
    Mode.HANWA: "和",
}


class Interpreter:
    def __init__(self, compiled: Compiled, max_split_kanji: int = 3):
        self.c = compiled
        self.max_split_kanji = max_split_kanji
        self.head_max = max(
            (len(k) for k in (*compiled.heads, *compiled.compound)), default=0
        )

    def _pure_strict(self, buf: str) -> list[str]:
        """buf を全体で pure の各表として読んだ結果（候補の最下位に並ぶもの）。"""
        out: list[str] = []
        for table, maxlen in zip(self.c.pures, self.c.pure_max):
            p = parse_kana(table, maxlen, buf)
            if p and p not in out:
                out.append(p)
        return out

    def pure_choices(self, buf: str, mode: Mode, force: bool = True) -> list[tuple[int, str]]:
        """無変換キーを押す順に選べる pure。[(表の番号, 文字列)]。表の番号は設定の pure に書いた順（0 から）。

        force が真なら、全部の表が並ぶ（押す回数が表ごとに決まる）。読めない文字は、打ったままの文字で残す
        （kataqana → カタqアナ。1字も読めなければ、打ったまま）。
        偽なら、全部読めた表だけが並ぶ（押す回数は打鍵によって変わる）。
        """
        if not buf or mode is not Mode.HANWA or buf.startswith(BOUNDARY_KEY):
            return []
        out: list[tuple[int, str]] = []
        for i, (table, maxlen) in enumerate(zip(self.c.pures, self.c.pure_max)):
            if force:
                out.append((i, parse_kana_loose(table, maxlen, buf)))
            else:
                p = parse_kana(table, maxlen, buf)
                if p:
                    out.append((i, p))
        return out

    def pure_text(self, buf: str, mode: Mode, index: int) -> str | None:
        """pure の index 番目（設定の順、0 から）の表で読んだ文字列。読めない文字は打ったまま。表が無ければ None。"""
        if not buf or mode is not Mode.HANWA or buf.startswith(BOUNDARY_KEY):
            return None
        if not 0 <= index < len(self.c.pures):
            return None
        return parse_kana_loose(self.c.pures[index], self.c.pure_max[index], buf)

    def candidates(self, buf: str, mode: Mode) -> list[str]:
        if not buf or mode is Mode.DIRECT:
            return []
        c = self.c

        base = buf
        if base.startswith(BOUNDARY_KEY):
            return []

        kanji_only = mode is Mode.KANJI
        tails = list(zip(c.tails, c.tail_max))
        n = len(base)
        out: list[str] = []
        seen: set[str] = set()

        def add(text: str) -> None:
            if text not in seen:
                seen.add(text)
                out.append(text)

        def tail_of(rest: str) -> list[str]:
            """rest を尾辞として読んだ結果。tail の表の順（表ごとに別々に読む。混ぜない）。読めなければ空。"""
            if not rest:
                return [""]
            if kanji_only:
                return []
            out_: list[str] = []
            for table, maxlen in tails:
                t = parse_kana(table, maxlen, rest)
                if t is not None and t not in out_:
                    out_.append(t)
            return out_

        def tail_from(pushback: str, i: int) -> list[str]:
            """位置 i から後ろ（pushback を先頭に戻したもの）を、尾辞として読む。"""
            if not pushback:
                while i < n and base[i] == BOUNDARY_KEY:
                    i += 1
            return tail_of(pushback + base[i:])

        if not kanji_only:
            # 首辞が 0 個（全体が尾辞）。首辞の数が最も少ないので先頭
            for t in tail_of(base):
                add(t)

        for text in self._head_candidates(base, tail_from, kanji_only):
            add(text)

        # pure（単独で構成するもの）が最下位
        if not kanji_only:
            for p in self._pure_strict(base):
                add(p)
        return out

    def _head_candidates(self, s: str, tail_from, kanji_only: bool) -> list[str]:
        """首辞+ 尾辞? として読めるものを（首辞が 0 個のものは candidates が先に出す）、首辞の数が少ない順に出す（同じ数なら貪欲＝前から長い順）。

        BOUNDARY_KEY（'）は、首辞の切れ目を明示する。首辞は ' をまたげない。
        """
        c = self.c
        n = len(s)
        hmax = self.head_max
        cap = self.max_split_kanji

        # exact(i, r): 位置 i 以降を、ちょうど r 個の首辞（と、あれば尾辞）で読めるか
        memo: dict[tuple[int, int], bool] = {}

        def steps(i: int):
            """位置 i で首辞を1つ取る選択肢: (長さ, 種類, 出力, 残す入力, あとに首辞を続けられるか)。長い順、同じ長さなら compound が先。"""
            for L in range(min(hmax, n - i), 0, -1):
                stroke = s[i : i + L]
                for text, pb, has_kana, cont in c.compound.get(stroke, ()):
                    if kanji_only and has_kana:
                        continue
                    yield L, "compound", text, pb, cont
                for ch in c.heads.get(stroke, ()):
                    yield L, "head", ch, "", True

        def exact(i: int, r: int) -> bool:
            key = (i, r)
            if key in memo:
                return memo[key]
            res = False
            if i < n and s[i] == BOUNDARY_KEY:
                res = exact(i + 1, r)
            elif r == 0:
                res = bool(tail_from("", i))
            else:
                seen_stroke: set[tuple[int, str]] = set()
                for L, kind, text, pb, cont in steps(i):
                    if not cont and r != 1:
                        continue  # 首辞が続けられない compound は、最後の首辞にしか使えない
                    if pb:
                        if r == 1 and tail_from(pb, i + L):
                            res = True
                            break
                    elif (L, kind) not in seen_stroke:
                        seen_stroke.add((L, kind))
                        if exact(i + L, r - 1):
                            res = True
                            break
            memo[key] = res
            return res

        results: list[str] = []

        def walk(i: int, r: int, acc: str):
            if i < n and s[i] == BOUNDARY_KEY:
                yield from walk(i + 1, r, acc)
                return
            taken: dict[tuple[int, str], int] = {}
            for L, kind, text, pb, cont in steps(i):
                j = i + L
                if not cont and r != 1:
                    continue
                if pb:
                    if r != 1:
                        continue
                    for t in tail_from(pb, j):
                        yield acc + text + t
                    continue
                if not exact(j, r - 1):
                    continue
                whole = i == 0 and j == n and r == 1
                if kind == "head" and not whole:
                    k = taken.get((L, kind), 0)
                    if k >= cap:
                        continue
                    taken[(L, kind)] = k + 1
                if r == 1:
                    for t in tail_from("", j):
                        yield acc + text + t
                else:
                    yield from walk(j, r - 1, acc + text)

        for r in range(1, MAX_HEADS + 1):
            if not exact(0, r):
                continue
            for text in walk(0, r, ""):
                results.append(text)
                if len(results) >= MAX_CANDIDATES:
                    return results
        return results
