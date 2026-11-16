"""打鍵列の解釈（バッファ → 候補）。ibus には依存しない。

考え方: どの打鍵列も「首辞」から始まり、そのあとに「尾辞」（仮名）が続く。

  首辞 = head の字（倉頡）／ compound の項目（熟語・送り仮名・首辞となる仮名）／ 空文字
  尾辞 = tail の仮名表で最後まで読める仮名の連なり

候補は、首辞に使う打鍵の長さが長いものから順に並ぶ。同じ長さなら compound、head、空首辞の順。
同じ並びの中では、表に書いてある順。仮名だから優先される、ということはない。

そのあとに、空首辞（尾辞だけ）、そして pure（単独で構成するもの。片仮名など）が、最も低い優先度で並ぶ。
pure は、他の解釈と並行して、いつも変換される。

末尾が z の打鍵列は、z を外した残りについて、空首辞と pure だけに候補を絞る。
"""

from __future__ import annotations

from enum import Enum

from .kana import parse_kana
from .tables import Compiled

__all__ = ["Mode", "MODE_ORDER", "MODE_LABELS", "Interpreter", "parse_kana"]

NARROW_KEY = "z"  # 末尾に付けると、仮名（空首辞と pure）だけに候補を絞るキー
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

    def candidates(self, buf: str, mode: Mode) -> list[str]:
        if not buf or mode is Mode.DIRECT:
            return []
        c = self.c

        # 末尾の z は、仮名（空首辞と pure）だけに絞り込む合図
        narrowed = buf.endswith(NARROW_KEY)
        base = buf[:-1] if narrowed else buf
        if not base or base.startswith(BOUNDARY_KEY):
            return []

        kanji_only = mode is Mode.KANJI
        if narrowed and kanji_only:
            return []
        tail, tmax = c.tail, c.tail_max
        n = len(base)
        out: list[str] = []
        seen: set[str] = set()

        def add(text: str) -> None:
            if text not in seen:
                seen.add(text)
                out.append(text)

        def tail_of(rest: str) -> str | None:
            if not rest:
                return ""
            if kanji_only:
                return None
            return parse_kana(tail, tmax, rest)

        def tail_from(pushback: str, i: int) -> str | None:
            """位置 i から後ろ（pushback を先頭に戻したもの）を、尾辞として読む。"""
            if not pushback:
                while i < n and base[i] == BOUNDARY_KEY:
                    i += 1
            return tail_of(pushback + base[i:])

        if not narrowed:
            out_heads = self._head_candidates(base, tail_from, kanji_only)
            for text in out_heads:
                add(text)

        if not kanji_only:
            # 空の首辞（尾辞だけ）
            t = parse_kana(tail, tmax, base)
            if t is not None:
                add(t)
            # pure（単独で構成するもの）が最下位
            for table, maxlen in zip(c.pures, c.pure_max):
                p = parse_kana(table, maxlen, base)
                if p:
                    add(p)
        return out

    def _head_candidates(self, s: str, tail_from, kanji_only: bool) -> list[str]:
        """首辞+ 尾辞? として読めるものを、首辞の数が少ない順に出す（同じ数なら貪欲＝前から長い順）。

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
                res = tail_from("", i) is not None
            else:
                seen_stroke: set[tuple[int, str]] = set()
                for L, kind, text, pb, cont in steps(i):
                    if not cont and r != 1:
                        continue  # 首辞が続けられない compound は、最後の首辞にしか使えない
                    if pb:
                        if r == 1 and tail_from(pb, i + L) is not None:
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
                    t = tail_from(pb, j)
                    if t is not None:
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
                    t = tail_from("", j)
                    if t is not None:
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
