"""利用者の例文を、打鍵列どおりに打って確かめる。

首辞* 尾辞? なので、仮名として読めるまとまりは、スペースだけで平仮名になる（首辞リストに入れなくてよい）。
その代わり、倉頡のコードが仮名として読めてしまう字（法 = egi → えぎ）は、数字キー（1 = 2番目）で選ぶ。
  ひらがなは → firaganafa   しているのです → siteirunodesu   （ローマ は pure なので ro-ma のまま）
"""

from __future__ import annotations

from c01.core import Mode
from c01.session import Key, Session

KEYS = (
    "hdi fa tca hjhne,firaganafa ynib fbrlb no ro-ma jnd oh ks de,"
    "etlo jnd fa oiar grmbc jjomn oh egi1de oh ks siteirunodesu "
)
EXPECTED = "私は普段、ひらがなは通常のローマ字入力で、漢字は倉頡輸入法で入力しているのです"


def run(compiled, cfg, keys):
    s = Session(compiled, cfg, Mode.HANWA)
    out = []
    for ch in keys:
        key = Key(name="space", char=" ") if ch == " " else Key(char=ch)
        r = s.handle(key)
        assert not r.error, f"{ch!r} の直前で解釈できなかった: buf={s.buf!r}"
        out.append(r.commit)
    return "".join(out)


def test_user_example(user_compiled, user_cfg):
    assert run(user_compiled, user_cfg, KEYS) == EXPECTED


def test_hiragana_comes_first_even_if_not_in_a_list(user_compiled, user_cfg):
    """仮名は、首辞リストに入っていなくても、読めれば先頭（首辞が 0 個）。pure（ヒ）は最下位。"""
    s = Session(user_compiled, user_cfg, Mode.HANWA)
    for ch in "fi":
        s.handle(Key(char=ch))
    assert s.cands[0] == "ひ" and s.cands[-1] == "ヒ"


def test_muhenkan_commits_pure_without_space(user_compiled, user_cfg):
    s = Session(user_compiled, user_cfg, Mode.HANWA)
    for ch in "fi":
        s.handle(Key(char=ch))
    s.handle(Key(name="Muhenkan"))
    assert s.preedit == "ヒ"
    assert s.handle(Key(char="n")).commit == "ヒ" and s.buf == "n"
