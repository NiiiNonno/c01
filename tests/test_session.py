from __future__ import annotations

import pytest

from c01.config import Config
from c01.core import Mode
from c01.session import Key, Session


def make(compiled, mode=Mode.HANWA, **cfg):
    return Session(compiled, Config(**cfg), mode)


def typed(s: Session, keys: str):
    """文字列を1文字ずつ打つ。確定された文字を集めて返す。"""
    out = []
    for ch in keys:
        key = Key(name="space", char=" ") if ch == " " else Key(char=ch)
        r = s.handle(key)
        out.append(r.commit)
    return "".join(out)


def press(s: Session, name: str, **mods):
    return s.handle(Key(name=name, **mods))


@pytest.fixture
def s(hepburn_compiled):
    return make(hepburn_compiled)


def test_space_commits_first_candidate(s):
    assert typed(s, "a ") == "日"
    assert s.buf == ""


def test_second_candidate_by_down_arrow_then_space(s):
    typed(s, "ni")
    assert s.cands[:2] == ["に", "夕"]
    press(s, "Down")
    assert s.cursor == 1
    assert press(s, "space").commit == "夕"


def test_digit_selects_on_current_page(s):
    typed(s, "ni")
    r = s.handle(Key(char="1"))
    assert r.commit == "夕"


def test_digit_zero_is_first_of_page_like_space(s):
    typed(s, "ni")
    assert s.handle(Key(char="0")).commit == "に"


def test_digit_out_of_range_is_error(s):
    typed(s, "hdi")
    n = len(s.cands)
    r = s.handle(Key(char=str(min(9, n))))  # 候補数ちょうどの番号は存在しない
    if n <= 9:
        assert r.error and r.handled and not r.commit
        assert s.buf == "hdi"  # 何も入力せず、書きかけも残る


def test_space_without_interpretation_is_error_and_inputs_nothing(s):
    typed(s, "ax")
    r = press(s, "space")
    assert r.error and r.handled and r.commit == ""
    assert s.buf == "ax"


def test_error_on_digit_when_uninterpretable(s):
    typed(s, "ax")
    r = s.handle(Key(char="1"))
    assert r.error and r.commit == ""


def test_symbol_commits_first_candidate_then_adds_symbol(s):
    typed(s, "hjhne")
    r = s.handle(Key(char=","))
    assert r.commit == "段、"


def test_symbol_without_interpretation_is_error(s):
    typed(s, "ax")
    r = s.handle(Key(char=","))
    assert r.error and r.commit == ""


def test_symbol_alone_when_empty(s):
    assert s.handle(Key(char=".")).commit == "。"
    assert s.handle(Key(char="!", shift=True)).commit == "！"


def test_space_when_empty_goes_to_app(s):
    r = press(s, "space")
    assert not r.handled and r.commit == ""


def test_unknown_char_when_empty_goes_to_app(s):
    assert not s.handle(Key(char="5")).handled
    assert not s.handle(Key(char="A", shift=True)).handled


def test_backspace_edits_buffer_and_recomputes(s):
    typed(s, "ni")
    assert s.cands[0] == "に"
    press(s, "BackSpace")
    assert s.buf == "n" and s.cands[0] == "弓"
    press(s, "BackSpace")
    assert s.buf == "" and s.cands == []
    assert not press(s, "BackSpace").handled  # 空なら、アプリのBackSpaceに任せる


def test_escape_cancels(s):
    typed(s, "hdi")
    r = press(s, "Escape")
    assert r.handled and r.commit == "" and s.buf == ""


def test_return_commits_typed_keys_as_is(s):
    typed(s, "hello")
    assert press(s, "Return").commit == "hello"


def test_return_when_empty_goes_to_app(s):
    assert not press(s, "Return").handled


def test_arrow_wraps_around(s):
    typed(s, "ni")
    n = len(s.cands)
    press(s, "Up")
    assert s.cursor == n - 1
    press(s, "Down")
    assert s.cursor == 0


def test_paging(hepburn_compiled):
    s = make(hepburn_compiled, page_size=2)
    typed(s, "giru")  # ['去る', '坮う', ...（首辞の数の順）…, 'ぎる', 'ギル']
    n = len(s.cands)
    assert n > 6
    press(s, "Page_Down")
    assert s.cursor == 2 and s.page_start == 2
    for _ in range(((n - 1) // 2) - 1):
        press(s, "Page_Down")
    assert s.page_start == ((n - 1) // 2) * 2  # 最後のページ
    press(s, "Page_Down")  # 最後のページの次は先頭へ
    assert s.cursor == 0
    press(s, "Page_Up")  # 先頭の前は最後のページへ
    last = ((n - 1) // 2) * 2
    assert s.page_start == last
    press(s, "Page_Up")
    assert s.page_start == last - 2


def test_digit_uses_current_page(hepburn_compiled):
    s = make(hepburn_compiled, page_size=2)
    typed(s, "giru")
    expected = s.cands[2 + 1]
    press(s, "Page_Down")
    assert s.handle(Key(char="1")).commit == expected


def test_direct_mode_passes_everything(hepburn_compiled):
    s = make(hepburn_compiled, Mode.DIRECT)
    assert not s.handle(Key(char="a")).handled
    assert not s.handle(Key(char=",")).handled


def test_ctrl_keys_pass_through(s):
    assert not s.handle(Key(char="c", ctrl=True)).handled
    typed(s, "hdi")
    assert not s.handle(Key(char="c", ctrl=True)).handled
    assert s.buf == "hdi"


def test_mode_key_cycles_and_clears(hepburn_compiled):
    s = make(hepburn_compiled)
    typed(s, "hdi")
    r = s.handle(Key(char="M", ctrl=True, shift=True))
    assert r.handled and s.mode is Mode.DIRECT and s.buf == ""
    s.handle(Key(char="M", ctrl=True, shift=True))
    assert s.mode is Mode.KANJI
    s.handle(Key(char="M", ctrl=True, shift=True))
    assert s.mode is Mode.HANWA


def test_kanji_mode_has_no_kana_candidates(hepburn_compiled):
    s = make(hepburn_compiled, Mode.KANJI)
    typed(s, "giru")
    assert "去る" not in s.cands and not {"ぎる", "ギル"} & set(s.cands)
    typed(s, "z")
    assert s.cands == []
    assert press(s, "space").error


def test_muhenkan_narrows_to_kana(s):
    typed(s, "kana")
    assert len(s.cands) > 2
    assert s.handle(Key(name="Muhenkan")).handled and s.narrowed
    assert s.cands == ["かな", "カナ"]
    assert s.handle(Key(char="1")).commit == "カナ"
    assert not s.narrowed  # 確定すると解除される
    typed(s, "kana")
    s.handle(Key(name="Muhenkan"))
    assert press(s, "space").commit == "かな"


def test_muhenkan_toggles_and_keeps_typing_narrowed(s):
    typed(s, "ka")
    s.handle(Key(name="Muhenkan"))
    typed(s, "na")
    assert s.buf == "kana" and s.cands == ["かな", "カナ"]  # 絞り込んだまま打ち続けられる
    s.handle(Key(name="Muhenkan"))
    assert not s.narrowed and len(s.cands) > 2  # もう一度押すと戻る


def test_muhenkan_without_composition_goes_to_app(s):
    assert not s.handle(Key(name="Muhenkan")).handled
    assert not s.narrowed


def test_z_is_just_a_key_now(s):
    """z は特別なキーではない。倉頡のコードや、仮名表（ざ行）の一部になるだけ。"""
    typed(s, "za")
    assert s.buf == "za" and s.cands[-2:] == ["ざ", "ザ"]


def test_muhenkan_katakana_word_with_long_vowel(s):
    typed(s, "yu-za-")
    s.handle(Key(name="Muhenkan"))
    assert press(s, "space").commit == "ユーザー"


def test_katakana_word_without_z(s):
    """pure は z なしでも並行して変換される。"""
    typed(s, "yu-za-")
    assert s.cands == ["ユーザー"]
    assert press(s, "space").commit == "ユーザー"


def test_preedit_latin_and_map(hepburn_compiled):
    s = make(hepburn_compiled)
    typed(s, "hdi")
    assert s.preedit == "hdi"
    from c01.tables import compile_tables

    s2 = Session(compile_tables(Config(preedit="map")), Config(preedit="map"), Mode.HANWA)
    typed(s2, "hdi")
    assert s2.preedit == "竹木戈"


def test_select_index(s):
    typed(s, "ni")
    assert s.select_index(1).commit == "夕"
    typed(s, "ni")
    assert s.select_index(99).error


def test_digit_is_a_key_when_the_head_table_uses_digits(hepburn_compiled):
    """大易のように数字を打鍵に使う表では、数字は候補の選択ではなく打鍵になる。"""
    import dataclasses

    c = dataclasses.replace(hepburn_compiled, heads={**hepburn_compiled.heads, "1a": ("甲",)},
                            buffer_chars=hepburn_compiled.buffer_chars | {"1"})
    s = make(c)
    typed(s, "1")
    assert s.buf == "1"
    typed(s, "a")
    assert s.cands[0] == "甲"


def test_shifted_symbol_is_a_key_when_the_table_uses_it(hepburn_compiled):
    import dataclasses

    c = dataclasses.replace(hepburn_compiled, heads={**hepburn_compiled.heads, "&1": ("言",)},
                            buffer_chars=hepburn_compiled.buffer_chars | {"&", "1"})
    s = make(c)
    assert s.handle(Key(char="&", shift=True)).handled
    typed(s, "1")
    assert s.buf == "&1" and s.cands[0] == "言"


def test_boundary_key_cannot_start_composition(s):
    assert not s.handle(Key(char="'")).handled
    assert s.buf == ""


def test_boundary_key_is_added_while_composing(s):
    typed(s, "a")
    assert s.handle(Key(char="'")).handled
    typed(s, "dm")
    assert s.buf == "a'dm" and s.cands[0] == "日本"
