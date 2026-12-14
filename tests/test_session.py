from __future__ import annotations

import pytest

from conftest import Config
from c01.session import Key, Session


def make(compiled, **cfg):
    return Session(compiled, Config(**cfg))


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
    assert typed(s, "a ") == "あ"  # 平仮名が先頭
    assert typed(s, "hdi ") == "私"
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
    assert not s.handle(Key(char="é")).handled


def test_backspace_edits_buffer_and_recomputes(s):
    typed(s, "ni")
    assert s.cands[0] == "に"
    press(s, "BackSpace")
    assert s.buf == "n" and s.cands[0] == "ん" and "弓" in s.cands  # 平仮名（ん）が先頭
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


def test_direct_config_passes_everything(hepburn_compiled):
    s = make(hepburn_compiled, head=[])
    assert not s.handle(Key(char="a")).handled
    assert not s.handle(Key(char=",")).handled


def test_ctrl_keys_pass_through(s):
    assert not s.handle(Key(char="c", ctrl=True)).handled
    typed(s, "hdi")
    assert not s.handle(Key(char="c", ctrl=True)).handled
    assert s.buf == "hdi"


def _mode_set(tmp_path, monkeypatch, top="", modes=None):
    """config.toml（最上位の設定 top と、[mode.*] の部分 modes）から ModeSet を作る。"""
    from c01.modeset import ModeSet
    from conftest import DEFAULT_MODES, write_default_config

    monkeypatch.setenv("C01_CONFIG_DIR", str(tmp_path / "cfg"))
    write_default_config(tmp_path / "cfg", top, DEFAULT_MODES if modes is None else modes)
    return ModeSet(tmp_path / "cfg/config.toml")


def _session_of(cs):
    return Session(cs.compiled(0), cs.config(0), cs, 0)


def test_mode_key_cycles_modes_and_clears(tmp_path, monkeypatch):
    cs = _mode_set(tmp_path, monkeypatch)
    assert cs.ids == ["default", "direct", "blue"]
    s = _session_of(cs)
    assert s.name == "預"
    typed(s, "hdi")
    r = s.handle(Key(char="M", ctrl=True, shift=True))
    assert r.handled and not r.error and s.name == "直" and s.direct and s.buf == ""
    assert not s.handle(Key(char="a")).handled  # 直接入力: キーはアプリへ
    s.handle(Key(char="M", ctrl=True, shift=True))
    assert s.name == "蒼" and not s.direct
    s.handle(Key(char="M", ctrl=True, shift=True))
    assert s.name == "預" and s.index == 0


def test_kanji_mode_has_no_kana_candidates(tmp_path, monkeypatch):
    cs = _mode_set(tmp_path, monkeypatch)
    s = Session(cs.compiled(2), cs.config(2), cs, 2)
    typed(s, "giru")
    assert "去る" not in s.cands and not {"ぎる", "ギル"} & set(s.cands)
    typed(s, "z")
    assert press(s, "space").error or s.cands  # z は倉頡の字にもなる


def test_order_sets_the_sequence_and_the_first_is_used(tmp_path, monkeypatch):
    modes = (
        '[mode.c]\nname = "丙"\n'  # order が無いものは最後
        '[mode.a]\norder = 2\nname = "甲"\n'
        '[mode.b]\norder = 1\nname = "乙"\nhead = ["cangjie5"]\n'
    )
    cs = _mode_set(tmp_path, monkeypatch, modes=modes)
    assert cs.ids == ["b", "a", "c"] and cs.config(0).name == "乙"


def test_mode_table_holds_only_the_differences_and_a_name(tmp_path, monkeypatch):
    modes = (
        '[mode.default]\norder = 0\n'
        '[mode.mine]\norder = 1\nname = "私の mode"\ndescription = "ページを小さく"\npage_size = 3\n'
    )
    cs = _mode_set(tmp_path, monkeypatch, 'page_size = 10\nhead = ["cangjie5"]\n', modes)
    base, mine = cs.config(0), cs.config(1)
    assert base.page_size == 10 and mine.page_size == 3  # 最上位の値を、mode の表が上書きする
    assert mine.name == "私の mode" and mine.description == "ページを小さく" and mine.head == ["cangjie5"]
    s = _session_of(cs)
    s.cycle_mode()
    assert s.page_size == 3 and s.name == "私の mode"  # 切り替えると、設定の値が変わる
    s.cycle_mode()
    assert s.page_size == 10


def test_mode_without_name_uses_its_id(tmp_path, monkeypatch):
    cs = _mode_set(tmp_path, monkeypatch, modes="[mode.plain]\npage_size = 4\n")
    assert cs.config(0).name == "plain"


def test_bundled_modes_are_used_when_config_has_no_mode(tmp_path, monkeypatch):
    from c01.modeset import ModeSet

    monkeypatch.setenv("C01_CONFIG_DIR", str(tmp_path / "cfg"))  # config.toml が無い
    cs = ModeSet()
    assert cs.ids[:3] == ["default", "direct", "blue"]


def test_own_modes_replace_the_bundled_ones(tmp_path, monkeypatch):
    cs = _mode_set(tmp_path, monkeypatch, modes='[mode.only]\nhead = ["cangjie5"]\n')
    assert cs.ids == ["only"]


def test_old_configs_and_mode_items_are_rejected_with_a_hint(tmp_path, monkeypatch):
    from c01.config import ConfigError

    for top in ('configs = ["default"]\n', 'mode = "default"\n'):
        with pytest.raises(ConfigError, match="廃止"):
            _mode_set(tmp_path, monkeypatch, top=top, modes="")


def test_mode_table_rejects_unknown_items_and_bad_order(tmp_path, monkeypatch):
    from c01.config import ConfigError

    for modes in ('[mode.a]\nzzz = 1\n', '[mode.a]\norder = "x"\n'):
        with pytest.raises(ConfigError):
            _mode_set(tmp_path, monkeypatch, modes=modes)


def test_switching_to_a_broken_mode_keeps_the_current_one(tmp_path, monkeypatch):
    modes = (
        '[mode.default]\norder = 0\nname = "預"\nhead = ["cangjie5"]\n'
        '[mode.broken]\norder = 1\nhead = ["no-such-table"]\n'
    )
    cs = _mode_set(tmp_path, monkeypatch, modes=modes)
    s = _session_of(cs)
    r = s.handle(Key(char="M", ctrl=True, shift=True))
    assert r.handled and r.error and s.index == 0 and s.name == "預"


def test_switching_compiles_each_mode_separately(tmp_path, monkeypatch):
    cs = _mode_set(tmp_path, monkeypatch)
    assert cs.compiled(0).tails and not cs.compiled(2).tails and cs.compiled(1).heads == {}
    assert cs.compiled(2) is cs.compiled(2)  # 一度読んだものは使い回す


def test_muhenkan_selects_pure_and_space_commits(s):
    typed(s, "kana")
    assert s.cands[0] == "かな"  # 平仮名が先頭
    r = s.handle(Key(name="Muhenkan"))
    assert r.handled and not r.commit and not r.error
    assert s.pure_text == "カナ" and s.preedit == "カナ"
    assert press(s, "space").commit == "カナ"  # スペースは確定だけ
    assert s.buf == "" and s.pure_idx is None


def test_muhenkan_then_next_key_commits_pure_and_starts_over(s):
    typed(s, "kana")
    s.handle(Key(name="Muhenkan"))
    r = s.handle(Key(char="h"))
    assert r.commit == "カナ" and r.handled and s.buf == "h" and s.pure_idx is None
    typed(s, "di")
    assert s.cands[0] == "私"


def test_muhenkan_then_symbol_commits_pure_with_the_symbol(s):
    typed(s, "kana")
    s.handle(Key(name="Muhenkan"))
    r = s.handle(Key(char=","))
    assert r.commit == "カナ、" and s.buf == ""


def test_muhenkan_return_commits_pure(s):
    typed(s, "kana")
    s.handle(Key(name="Muhenkan"))
    assert press(s, "Return").commit == "カナ"


def test_muhenkan_escape_and_backspace_leave_the_pick(s):
    typed(s, "kana")
    s.handle(Key(name="Muhenkan"))
    r = press(s, "Escape")
    assert r.handled and not r.commit and s.pure_idx is None and s.buf == "kana"
    s.handle(Key(name="Muhenkan"))
    press(s, "BackSpace")
    assert s.pure_idx is None and s.buf == "kan"


def test_muhenkan_katakana_word_with_long_vowel(s):
    typed(s, "yu-za-")
    s.handle(Key(name="Muhenkan"))
    assert press(s, "space").commit == "ユーザー"


def test_muhenkan_keeps_unreadable_chars_as_typed(s):
    typed(s, "kataqana")
    assert s.handle(Key(name="Muhenkan")).handled
    assert s.preedit == "カタqアナ"
    assert press(s, "space").commit == "カタqアナ"


def test_muhenkan_shows_even_what_cannot_be_read_at_all(s):
    """全く読めなくても、打ったまま出す（押す回数を表ごとに固定するため）。"""
    typed(s, "qq")
    r = s.handle(Key(name="Muhenkan"))
    assert r.handled and not r.error and s.pure_idx == 0
    assert s.preedit in ("qq", "ッq")
    assert press(s, "space").commit in ("qq", "ッq")


def test_muhenkan_without_composition_goes_to_app(s):
    assert not s.handle(Key(name="Muhenkan")).handled
    assert s.pure_idx is None


def test_muhenkan_cycles_through_the_pure_tables(tmp_path, monkeypatch):
    from conftest import write_csv
    from c01.tables import compile_tables

    monkeypatch.setenv("C01_DATA_DIR", str(tmp_path))
    write_csv(tmp_path / "tail/t.csv", [("ka", "か")])
    write_csv(tmp_path / "pure/p1.csv", [("ka", "カ")])
    write_csv(tmp_path / "pure/p2.csv", [("ka", "ｶ")])
    cfg = Config(tail="t", pure=["p1", "p2"], head=["cangjie5"], compound=[])
    s = Session(compile_tables(cfg), cfg)
    typed(s, "ka")
    assert s.cands[0] == "か"
    seen = []
    for _ in range(3):
        s.handle(Key(name="Muhenkan"))
        seen.append(s.preedit)
    assert seen == ["カ", "ｶ", "カ"]  # 押すたびに次の表。最後の次は最初に戻る
    assert press(s, "space").commit == "カ"


def test_z_is_just_a_key_now(s):
    """z は特別なキーではない。倉頡のコードや、仮名表（ざ行）の一部になるだけ。"""
    typed(s, "za")
    assert s.buf == "za" and s.cands[-2:] == ["ざ", "ザ"]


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

    s2 = Session(compile_tables(Config(preedit="map")), Config(preedit="map"))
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


# ---- 無変換のあとの数字キー・pure_force ---------------------------------------------------

def _two_pures(tmp_path, monkeypatch, **cfg):
    from conftest import write_csv
    from c01.tables import compile_tables

    monkeypatch.setenv("C01_DATA_DIR", str(tmp_path))
    write_csv(tmp_path / "tail/t.csv", [("ka", "か"), ("ta", "た")])
    write_csv(tmp_path / "pure/p1.csv", [("ka", "カ"), ("ta", "タ")])
    write_csv(tmp_path / "pure/p2.csv", [("ka", "ｶ")])
    write_csv(tmp_path / "pure/p3.csv", [("ka", "k")])
    c = Config(tail="t", pure=["p1", "p2", "p3"], head=["cangjie5"], compound=[], **cfg)
    return Session(compile_tables(c), c)


def test_digit_after_muhenkan_selects_pure_by_number(tmp_path, monkeypatch):
    s = _two_pures(tmp_path, monkeypatch)
    typed(s, "kata")
    s.handle(Key(name="Muhenkan"))
    assert s.preedit == "カタ" and s.pure_idx == 0
    r = s.handle(Key(char="2"))
    assert r.handled and not r.commit and s.pure_idx == 2
    assert s.preedit == "kta"  # p3 は ka → k だけ。ta は読めないので打ったまま
    s.handle(Key(char="1"))
    assert s.pure_idx == 1 and s.preedit == "ｶta"  # 読めない ta は打ったまま
    s.handle(Key(char="0"))
    assert press(s, "space").commit == "カタ"


def test_digit_out_of_range_is_error_and_keeps_the_pick(tmp_path, monkeypatch):
    s = _two_pures(tmp_path, monkeypatch)
    typed(s, "ka")
    s.handle(Key(name="Muhenkan"))
    r = s.handle(Key(char="3"))
    assert r.error and r.handled and s.pure_idx == 0 and s.preedit == "カ"


def test_digit_selects_by_config_order_even_without_force(tmp_path, monkeypatch):
    s = _two_pures(tmp_path, monkeypatch, pure_force=False)
    typed(s, "kata")
    s.handle(Key(name="Muhenkan"))
    assert s.pure_idx == 0  # 全部読めたのは p1 だけ
    s.handle(Key(name="Muhenkan"))
    assert s.pure_idx == 0  # 並びに他の表が無いので、回数は変わらない
    s.handle(Key(char="1"))
    assert s.pure_idx == 1 and s.preedit == "ｶta"  # 数字なら、読めなくても、設定の順の表で出す


def test_muhenkan_count_is_fixed_by_force_and_varies_without(tmp_path, monkeypatch):
    s = _two_pures(tmp_path, monkeypatch)  # force（既定）
    typed(s, "kata")
    seen = []
    for _ in range(4):
        s.handle(Key(name="Muhenkan"))
        seen.append(s.pure_idx)
    assert seen == [0, 1, 2, 0]  # 読めるかどうかに関係なく、表の順
    s2 = _two_pures(tmp_path, monkeypatch, pure_force=False)
    typed(s2, "ka")
    seen2 = []
    for _ in range(4):
        s2.handle(Key(name="Muhenkan"))
        seen2.append(s2.pure_idx)
    assert seen2 == [0, 1, 2, 0]  # ka は全部の表で読める
    s2.reset()
    typed(s2, "kata")
    s2.handle(Key(name="Muhenkan"))
    s2.handle(Key(name="Muhenkan"))
    assert s2.pure_idx == 0  # kata を読めるのは p1 だけ。押す回数が打鍵で変わる


def test_digit_is_an_ordinary_key_after_muhenkan_when_the_table_uses_digits(hepburn_compiled):
    import dataclasses

    c = dataclasses.replace(hepburn_compiled, buffer_chars=hepburn_compiled.buffer_chars | {"1"})
    s = make(c)
    typed(s, "kana")
    s.handle(Key(name="Muhenkan"))
    r = s.handle(Key(char="1"))
    assert r.commit == "カナ" and s.buf == "1" and s.pure_idx is None


def test_capital_letters_are_always_keystrokes(s):
    """大文字（Shift つきの英字）も、小文字と同じく打鍵。何も打っていなくても打ち始められる。"""
    assert s.handle(Key(char="A", shift=True)).handled and s.buf == "A"
    s.reset()
    typed(s, "hdi")
    s.handle(Key(char="A", shift=True))
    assert s.buf == "hdiA"  # 候補の確定ではなく、続きの打鍵
    s.reset()
    typed(s, "Hello")
    assert s.buf == "Hello" and press(s, "Return").commit == "Hello"  # 英単語は Return でそのまま確定
