from __future__ import annotations

import pytest

from c01.config import Config
from c01.core import Interpreter, Mode, parse_kana
from c01.sections import load_sections
from c01.tables import compile_tables
from conftest import write_csv


@pytest.fixture(scope="module")
def interp(hepburn_compiled):
    return Interpreter(hepburn_compiled)


def cands(interp, buf, mode=Mode.HANWA, narrowed=False):
    return interp.candidates(buf, mode, narrowed)


def narrow(interp, buf, mode=Mode.HANWA):
    """無変換キーで仮名だけに絞った状態。"""
    return interp.candidates(buf, mode, True)


# ---- 仮名の読み取り（尾辞・z の部品） ----------------------------------------

def test_parse_kana_basic(hepburn_compiled):
    c = hepburn_compiled
    assert parse_kana(c.tail, c.tail_max, "kana") == "かな"
    assert parse_kana(c.tail, c.tail_max, "onna") == "おんな"  # n + na ではなく ん + な
    assert parse_kana(c.tail, c.tail_max, "kekkon") == "けっこん"
    assert parse_kana(c.tail, c.tail_max, "k") is None
    assert parse_kana(c.tail, c.tail_max, "") == ""


def test_hiragana_table_has_no_contracted_sounds_or_hyphen(hepburn_compiled):
    c = hepburn_compiled
    pure, pmax = c.pures[0], c.pure_max[0]
    assert parse_kana(c.tail, c.tail_max, "kya") is None
    assert parse_kana(c.tail, c.tail_max, "kilya") == "きゃ"
    assert parse_kana(c.tail, c.tail_max, "yu-za-") is None  # ー は平仮名表に無い
    assert parse_kana(pure, pmax, "kya") == "キャ"


# ---- 長さで決まる（仮名だから優先、ということはない） ----------------------------

def test_whitelisted_kana_wins_only_on_equal_length(interp):
    """ni: 同じ長さなら compound（に）が head（夕）に勝つ。"""
    c = cands(interp, "ni")
    assert c[0] == "に" and c[1] == "夕"


def test_longer_head_char_beats_whitelisted_kana(interp):
    """niyo: 4打鍵の癶 が、に+よ（2打鍵の首辞）より先。"""
    c = cands(interp, "niyo")
    assert c[0] == "癶"
    assert c.index("癶") < c.index("によ")


def test_longer_whitelisted_entries_win(interp):
    assert cands(interp, "niyoru")[0] == "による"
    assert cands(interp, "niyotte")[0] == "によって"


def test_kana_not_in_whitelist_is_not_preferred(interp):
    """a は日。あ はリストに無いので、漢字のあと（空首辞なので最下位）。"""
    c = cands(interp, "a")
    assert c[:2] == ["日", "曰"]
    assert c[-2:] == ["あ", "ア"]  # 空首辞（尾辞だけ）、その次が pure


def test_empty_head_is_lowest(interp):
    """全体が仮名として読めても、空の首辞は最下位。"""
    c = cands(interp, "ai")
    assert c[0] == "旷" and c[-2:] == ["あい", "アイ"]
    assert "日い" in c and c.index("日い") < c.index("あい")


def test_no_duplicates(interp):
    c = cands(interp, "ni")
    assert len(c) == len(set(c))


# ---- 去る問題 ---------------------------------------------------------------

def test_okurigana_list_fixes_saru(interp):
    c = cands(interp, "giru")
    assert c[0] == "去る"
    assert c.index("去る") < c.index("坮う")
    assert c[-2:] == ["ぎる", "ギル"]


def test_okurigana_wildcard_forms(interp):
    assert cands(interp, "gira")[0] == "去ら"
    assert cands(interp, "giri")[0] == "去り"
    assert cands(interp, "gire")[0] == "去れ"


def test_okurigana_with_geminate_then_tail(interp):
    """去っ（促音の形 tt で終わる首辞）のあとに尾辞 て が続く: gitte → 去って"""
    assert cands(interp, "gitte")[0] == "去って"


def test_head_then_tail_still_works(interp):
    c = cands(interp, "gitte")
    assert "去って" in c


# ---- 熟語・連続した倉頡・漢かな字 ---------------------------------------------------

def test_consecutive_cangjie_from_jukugo(interp):
    assert cands(interp, "oiargrmbc")[0] == "倉頡"  # 熟語（首辞1つ）が、字を並べたもの（首辞2つ以上）より先
    assert cands(interp, "oiargrmbc", Mode.KANJI)[0] == "倉頡"


def test_mixed_entries_round_trip(hepburn_compiled):
    """熟語リストの「真ん中」「ラ行」「その他」「真っ当」を、逆変換した打鍵列で打てる。"""
    from c01.tables import Reverse

    interp = Interpreter(hepburn_compiled)
    rev = Reverse(
        {k: list(v) for k, v in hepburn_compiled.heads.items()}, [hepburn_compiled.tail, *hepburn_compiled.pures]
    )
    for word in ("真ん中", "ラ行", "その他", "真っ当"):
        strokes = rev.strokes(word)
        assert strokes, word
        stroke, pb = strokes[0]
        assert not pb
        assert interp.candidates(stroke, Mode.HANWA)[0] == word, (word, stroke)


def test_nn_vowel_ambiguity_is_filtered(hepburn_compiled):
    """ほんの を ho+n+no = hono と打つと ほの と読まれてしまうので、その打鍵列は作らない。"""
    from c01.tables import Reverse

    rev = Reverse({}, [hepburn_compiled.tail, *hepburn_compiled.pures])
    strokes = [s for s, _ in rev.strokes("ほんの")]
    assert strokes and "hono" not in strokes
    assert "hon'no" in strokes


def test_small_tsu_before_kanji_needs_standalone_entry(tmp_path, monkeypatch):
    """っ<漢字> は、単独で っ を打てる入力が仮名表にあるときだけ。"""
    monkeypatch.setenv("C01_DATA_DIR", str(tmp_path))
    write_csv(tmp_path / "tail/mini.csv", [("ta", "た"), ("tt", "っ", "t"), ("to", "と")])
    write_csv(tmp_path / "head/mini.csv", [("真", "ab"), ("当", "cd")])
    (tmp_path / "compound").mkdir()
    (tmp_path / "compound/m.txt").write_text("[!x]\n真っ当\n", encoding="utf-8")
    cfg = Config(tail="mini", pure=[], head=["mini"], compound=["m"])
    c = compile_tables(cfg)
    assert c.compound == {}  # tt は「次の子音を残す」形なので、漢字の前には使えない
    assert any("真っ当" in w for w in c.warnings)

    write_csv(tmp_path / "tail/mini.csv", [("ta", "た"), ("tt", "っ", "t"), ("ltu", "っ"), ("to", "と")])
    c = compile_tables(cfg)
    assert list(c.compound) == ["abltucd"]
    assert Interpreter(c).candidates("abltucd", Mode.HANWA)[0] == "真っ当"


# ---- 無変換キー（仮名だけに絞る） ---------------------------------------------------------

def test_narrow_gives_hiragana_then_katakana_only(interp):
    assert narrow(interp, "kana") == ["かな", "カナ"]


def test_narrow_with_hyphen_is_katakana_only(interp):
    assert narrow(interp, "yu-za-") == ["ユーザー"]


def test_narrow_with_contracted_sound_is_katakana_only(interp):
    assert narrow(interp, "kya") == ["キャ"]


def test_narrow_alone_or_unreadable_is_empty(interp):
    assert narrow(interp, "") == []
    assert narrow(interp, "qq") == []


def test_narrow_ignores_heads_and_compounds(interp):
    """絞り込み中は、倉頡や首辞リストは候補に出ない。"""
    assert narrow(interp, "ni") == ["に", "ニ"]


def test_hyphen_is_just_a_long_vowel_in_pure(interp):
    """- は特別なキーではなく、片仮名表（pure）の ー。先頭にあっても同じ。"""
    assert cands(interp, "-katakana") == ["ーカタカナ"]
    assert narrow(interp, "katakana") == ["かたかな", "カタカナ"]
    assert narrow(interp, "-katakana") == ["ーカタカナ"]


# ---- pure（単独で構成するもの）は、絞り込みなしでも並行して変換される -------------------------

def test_pure_runs_in_parallel_without_z(interp):
    """平仮名表で読めず、- を含むので、片仮名だけが候補になる（絞り込みは要らない）。"""
    assert cands(interp, "yu-za-") == ["ユーザー"]
    assert cands(interp, "kyaku")[-1] == "キャク"


def test_pure_is_lowest_priority(interp):
    c = cands(interp, "kana")
    assert c[-2:] == ["かな", "カナ"]
    assert len(c) > 2  # 倉頡の候補が先に並ぶ


def test_narrow_only_narrows_the_same_pure_candidates(interp):
    assert narrow(interp, "kana") == cands(interp, "kana")[-2:]
    assert narrow(interp, "yu-za-") == cands(interp, "yu-za-")


def test_no_pure_tables_means_no_pure_candidates():
    it = Interpreter(compile_tables(Config(pure=[])))
    assert it.candidates("kana", Mode.HANWA)[-1] == "かな"
    assert it.candidates("yu-za-", Mode.HANWA) == []


# ---- モード ------------------------------------------------------------------

def test_kanji_mode_has_no_kana(interp):
    assert "去る" not in cands(interp, "giru", Mode.KANJI)  # 去る には仮名が入る
    assert not {"ぎる", "ギル"} & set(cands(interp, "giru", Mode.KANJI))
    assert narrow(interp, "kana", Mode.KANJI) == []
    assert cands(interp, "hdi", Mode.KANJI)[0] == "私"
    assert "あい" not in cands(interp, "ai", Mode.KANJI)


def test_direct_mode_gives_nothing(interp):
    assert cands(interp, "a", Mode.DIRECT) == []


def test_unreadable_gives_empty(interp):
    assert cands(interp, "ax") == []
    assert cands(interp, "axax") == []


def test_tail_katakana_is_wakan_konkou_kata(hepburn_compiled):
    """tail を片仮名にすると、首辞のあとの仮名が片仮名になる（和漢混淆・片）。"""
    c = compile_tables(Config(tail="katakana-hepburn"))
    it = Interpreter(c)
    assert it.candidates("giu", Mode.HANWA)[:1] == ["去ウ"]
    assert "去ク" in it.candidates("giku", Mode.HANWA)  # gi + ku の ku が片仮名になる
    assert not any("去く" in t for t in it.candidates("giku", Mode.HANWA))
    # 空首辞（尾辞だけ）も片仮名表で読む
    assert it.candidates("kyaku", Mode.HANWA)[-1] == "キャク"


# ---- 追加字・段階的な絞り込み ----------------------------------------------------

def test_custom_characters_present(interp):
    assert "々" in cands(interp, "ni", Mode.KANJI)
    assert "ヶ" in cands(interp, "oh", Mode.KANJI)


def test_max_split_limits_only_partial_matches(hepburn_compiled):
    few = Interpreter(hepburn_compiled, max_split_kanji=1)
    many = Interpreter(hepburn_compiled, max_split_kanji=3)
    assert len(few.candidates("niyo", Mode.HANWA)) < len(many.candidates("niyo", Mode.HANWA))
    # 全体が1字で読める候補は絞られない
    assert few.candidates("a", Mode.HANWA)[:2] == ["日", "曰"]


# ---- 首辞を複数並べる（首辞+ 尾辞?）。首辞の数が少ないものが先、同じなら前から長い順 --------------

def test_fewer_heads_come_first(interp):
    """赤い（首辞1つ＋尾辞）は、赤戈（首辞2つ）より先。"""
    c = cands(interp, "glnci")
    assert c[0] == "赤い"
    assert c.index("赤い") < c.index("赤戈")


def test_multiple_heads_are_joined(interp):
    """漢字 = etao + jnd。熟語リストに無くても、首辞を並べて打てる。"""
    assert "漢字" in cands(interp, "etaojnd")
    assert "漢字" in cands(interp, "etaojnd", Mode.KANJI)


def test_boundary_key_separates_heads(interp):
    """日本 = a + dm。adm と続けると別の字（1つの首辞）が先に出るので、' で区切る。"""
    assert "日本" not in cands(interp, "adm")[:3]
    assert cands(interp, "a'dm")[0] == "日本"


def test_boundary_key_cannot_be_crossed_by_a_head(interp):
    assert "杲む" not in cands(interp, "a'dm")  # ad が1つの首辞になる読みは、' に阻まれる
    assert cands(interp, "a'dm") and all(not t.startswith("杲") for t in cands(interp, "a'dm"))


def test_boundary_key_before_tail(interp):
    assert cands(interp, "hdi'ni")[0] == "私に"


def test_boundary_key_cannot_start_the_buffer(interp):
    assert cands(interp, "'hdi") == []


def test_candidates_are_capped(interp):
    from c01.core import MAX_CANDIDATES

    assert len(cands(interp, "ydhmljjomjvfhae")) <= MAX_CANDIDATES + 10  # 首辞の候補＋空首辞・pure


# ---- compound に首辞が続けられるか（[!…] は不可、[@…] は可） -------------------------

def test_compound_continuation_flag(tmp_path, monkeypatch):
    """絶対（abcd）のあとに 値（ef）が続けられるのは [@…] のときだけ。
    [!…] では、絶対値 は 首辞3つ（絶・対・値）としてしか読めず、首辞2つの 甲乙 より後ろになる。"""
    monkeypatch.setenv("C01_DATA_DIR", str(tmp_path))
    write_csv(tmp_path / "tail/mini.csv", [("ta", "た"), ("to", "と")])
    write_csv(
        tmp_path / "head/mini.csv",
        [("絶", "ab"), ("対", "cd"), ("値", "ef"), ("甲", "abc"), ("乙", "def")],
    )
    (tmp_path / "compound").mkdir()
    for mark in "@!":
        (tmp_path / f"compound/m{ord(mark)}.txt").write_text(f"[{mark}x]\n絶対\n", encoding="utf-8")

    def run(mark):
        cfg = Config(tail="mini", pure=[], head=["mini"], compound=[f"m{ord(mark)}"])
        return Interpreter(compile_tables(cfg)).candidates("abcdef", Mode.KANJI)

    assert run("@")[0] == "絶対値"
    c = run("!")
    assert c.index("甲乙") < c.index("絶対値")
    # どちらでも、最後の首辞としては使える
    assert run("!")[0] != "絶対" and "絶対" in Interpreter(
        compile_tables(Config(tail="mini", pure=[], head=["mini"], compound=[f"m{ord('!')}"]))
    ).candidates("abcd", Mode.KANJI)


def test_section_continuation_mark(tmp_path):
    p = tmp_path / "t.txt"
    p.write_text("[!A]\n必ず\n[@B]\n絶対\n", encoding="utf-8")
    assert [(t, cont) for _, _, t, cont in load_sections(p)] == [("必ず", False), ("絶対", True)]
