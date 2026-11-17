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


def cands(interp, buf, mode=Mode.HANWA):
    return interp.candidates(buf, mode)


def picks(interp, buf, mode=Mode.HANWA, force=True):
    """無変換キーで選べる pure の文字列（表の順）。"""
    return [t for _, t in interp.pure_choices(buf, mode, force)]


# ---- 仮名の読み取り（尾辞・z の部品） ----------------------------------------

def test_parse_kana_basic(hepburn_compiled):
    c = hepburn_compiled
    assert parse_kana(c.tails[0], c.tail_max[0], "kana") == "かな"
    assert parse_kana(c.tails[0], c.tail_max[0], "onna") == "おんな"  # n + na ではなく ん + な
    assert parse_kana(c.tails[0], c.tail_max[0], "kekkon") == "けっこん"
    assert parse_kana(c.tails[0], c.tail_max[0], "k") is None
    assert parse_kana(c.tails[0], c.tail_max[0], "") == ""


def test_hiragana_table_has_no_contracted_sounds_or_hyphen(hepburn_compiled):
    c = hepburn_compiled
    pure, pmax = c.pures[0], c.pure_max[0]
    assert parse_kana(c.tails[0], c.tail_max[0], "kya") is None
    assert parse_kana(c.tails[0], c.tail_max[0], "kilya") == "きゃ"
    assert parse_kana(c.tails[0], c.tail_max[0], "yu-za-") is None  # ー は平仮名表に無い
    assert parse_kana(pure, pmax, "kya") == "キャ"


# ---- 首辞* 尾辞?: 首辞が 0 個（全体が平仮名）が先頭、そのあとは首辞の数と打鍵の長さ -------------

def test_hiragana_comes_first_when_the_whole_is_readable(interp):
    """首辞が 0 個（全体が尾辞）なので、読めるかぎり平仮名が先頭。"""
    assert cands(interp, "ni")[:2] == ["に", "夕"]
    assert cands(interp, "a")[:3] == ["あ", "日", "曰"]
    assert cands(interp, "ai")[0] == "あい"


def test_whitelisted_kana_wins_only_on_equal_length(interp):
    """ni: 平仮名のあと、同じ長さなら compound（に）と同じ字は重ならず、head（夕）が続く。"""
    c = cands(interp, "ni")
    assert c[0] == "に" and c[1] == "夕"


def test_longer_head_char_beats_whitelisted_kana(interp):
    """niyo: 平仮名（によ）のあと、4打鍵の癶 が、に+よ（首辞2つ）より先。"""
    c = cands(interp, "niyo")
    assert c[0] == "によ"
    assert c.index("癶") < c.index("外お")  # 癶は首辞1つ。外+お は首辞を2つ使う


def test_longer_whitelisted_entries_win(interp):
    assert cands(interp, "niyoru")[0] == "による"
    assert cands(interp, "niyotte")[0] == "によって"


def test_pure_is_not_before_heads_but_hiragana_is(interp):
    c = cands(interp, "a")
    assert c[0] == "あ"
    assert c[-1] == "ア"  # pure は最下位


def test_hiragana_first_then_heads_then_pure(interp):
    c = cands(interp, "ai")
    assert c[0] == "あい" and c[-1] == "アイ"
    assert "日い" in c and c.index("あい") < c.index("旷") < c.index("日い") < c.index("アイ")


def test_no_duplicates(interp):
    c = cands(interp, "ni")
    assert len(c) == len(set(c))


def test_unreadable_as_kana_starts_with_heads(interp):
    """仮名として読めなければ、首辞の候補が先頭（hdi は 私）。"""
    assert cands(interp, "hdi")[0] == "私"


# ---- 去る問題 ---------------------------------------------------------------

def test_okurigana_list_fixes_saru(interp):
    c = cands(interp, "giru")
    assert c[0] == "ぎる"  # 平仮名が先
    assert c[1] == "去る"  # 活用語（首辞1つ）が、首辞が2つの 坮う より先
    assert c.index("去る") < c.index("坮う")
    assert c[-1] == "ギル"


def test_okurigana_wildcard_forms(interp):
    assert cands(interp, "gira")[:2] == ["ぎら", "去ら"]
    assert cands(interp, "giri")[:2] == ["ぎり", "去り"]
    assert cands(interp, "gire")[:2] == ["ぎれ", "去れ"]


def test_okurigana_with_geminate_then_tail(interp):
    """去っ（促音の形 tt で終わる首辞）のあとに尾辞 て が続く: gitte → 去って"""
    assert cands(interp, "gitte")[:2] == ["ぎって", "去って"]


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
        {k: list(v) for k, v in hepburn_compiled.heads.items()}, [*hepburn_compiled.tails, *hepburn_compiled.pures]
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

    rev = Reverse({}, [*hepburn_compiled.tails, *hepburn_compiled.pures])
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


# ---- 無変換キー（pure を選んで確定する） -----------------------------------------------------

def test_picks_are_the_pure_readings(interp):
    assert picks(interp, "kana") == ["カナ"]
    assert picks(interp, "yu-za-") == ["ユーザー"]
    assert picks(interp, "kya") == ["キャ"]


def test_picks_keep_unreadable_chars_as_typed(interp):
    """読めない文字は、表を飛ばさずに、打ったままの文字で残す。"""
    assert picks(interp, "kataqana") == ["カタqアナ"]
    assert picks(interp, "kak") == ["カk"]
    assert picks(interp, "ax") == ["アx"]
    assert cands(interp, "kataqana")[-1] != "カタqアナ"  # 候補の最下位に並ぶのは、全部読めたものだけ


def test_picks_show_even_what_cannot_be_read_at_all(interp):
    """全く読めなくても、打ったまま出す（押す回数を表ごとに固定するため）。"""
    assert picks(interp, "qq") == ["ッq"] or picks(interp, "qq") == ["qq"]
    assert len(picks(interp, "qq")) == len(interp.c.pures)
    assert picks(interp, "") == []


def test_without_force_only_fully_readable_tables_are_listed(interp):
    assert picks(interp, "kataqana", force=False) == []
    assert picks(interp, "kana", force=False) == ["カナ"]


def test_picks_only_in_hanwa_mode(interp):
    assert picks(interp, "kana", Mode.KANJI) == [] and picks(interp, "kana", Mode.DIRECT) == []


def test_picks_follow_pure_order_with_table_numbers(tmp_path, monkeypatch):
    monkeypatch.setenv("C01_DATA_DIR", str(tmp_path))
    write_csv(tmp_path / "tail/t.csv", [("ka", "か")])
    write_csv(tmp_path / "pure/p1.csv", [("ka", "カ")])
    write_csv(tmp_path / "pure/p2.csv", [("ka", "ｶ"), ("ta", "ﾀ")])
    write_csv(tmp_path / "pure/p3.csv", [("ka", "カ")])
    c = compile_tables(Config(tail="t", pure=["p1", "p2", "p3"], head=[], compound=[]))
    it = Interpreter(c)
    # 同じ字面でも、表ごとに数える（押す回数を固定するため）
    assert it.pure_choices("ka", Mode.HANWA) == [(0, "カ"), (1, "ｶ"), (2, "カ")]
    assert it.pure_choices("kata", Mode.HANWA, force=False) == [(1, "ｶﾀ")]
    # 数字で選ぶ表は、いつも設定の順（force に関係しない）
    assert it.pure_text("kata", Mode.HANWA, 0) == "カta"
    assert it.pure_text("kata", Mode.HANWA, 1) == "ｶﾀ"
    assert it.pure_text("kata", Mode.HANWA, 3) is None and it.pure_text("", Mode.HANWA, 0) is None


def test_hyphen_is_just_a_long_vowel_in_pure(interp):
    """- は特別なキーではなく、片仮名表（pure）の ー。先頭にあっても同じ。"""
    assert cands(interp, "-katakana") == ["ーカタカナ"]
    assert cands(interp, "katakana")[0] == "かたかな" and cands(interp, "katakana")[-1] == "カタカナ"
    assert picks(interp, "-katakana")[0] == "ーカタカナ"


# ---- pure（単独で構成するもの）は、いつも並行して変換される ---------------------------------

def test_pure_runs_in_parallel(interp):
    """平仮名表で読めず、- を含むので、片仮名だけが候補になる。"""
    assert cands(interp, "yu-za-") == ["ユーザー"]
    assert cands(interp, "kyaku")[-1] == "キャク"


def test_pure_is_lowest_priority(interp):
    c = cands(interp, "kana")
    assert c[0] == "かな" and c[-1] == "カナ"
    assert len(c) > 2  # 倉頡の候補が間に並ぶ


def test_no_pure_tables_means_no_pure_candidates():
    it = Interpreter(compile_tables(Config(pure=[])))
    assert it.candidates("kana", Mode.HANWA)[0] == "かな"
    assert "カナ" not in it.candidates("kana", Mode.HANWA)
    assert it.candidates("yu-za-", Mode.HANWA) == []
    assert it.pure_choices("kana", Mode.HANWA) == []


# ---- モード ------------------------------------------------------------------

def test_kanji_mode_has_no_kana(interp):
    assert "去る" not in cands(interp, "giru", Mode.KANJI)  # 去る には仮名が入る
    assert not {"ぎる", "ギル"} & set(cands(interp, "giru", Mode.KANJI))
    assert picks(interp, "kana", Mode.KANJI) == []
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
    assert it.candidates("giu", Mode.HANWA)[:2] == ["ギウ", "去ウ"]
    assert "去ク" in it.candidates("giku", Mode.HANWA)  # gi + ku の ku が片仮名になる
    assert not any("去く" in t for t in it.candidates("giku", Mode.HANWA))
    # 首辞 0 個（尾辞だけ）も片仮名表で読む
    assert it.candidates("kyaku", Mode.HANWA)[0] == "キャク"


# ---- 追加字・段階的な絞り込み ----------------------------------------------------

def test_custom_characters_present(interp):
    assert "々" in cands(interp, "ni", Mode.KANJI)
    assert "ヶ" in cands(interp, "oh", Mode.KANJI)


def test_max_split_limits_only_partial_matches(hepburn_compiled):
    few = Interpreter(hepburn_compiled, max_split_kanji=1)
    many = Interpreter(hepburn_compiled, max_split_kanji=3)
    assert len(few.candidates("niyo", Mode.HANWA)) < len(many.candidates("niyo", Mode.HANWA))
    # 全体が1字で読める候補は絞られない
    assert few.candidates("a", Mode.HANWA)[1:3] == ["日", "曰"]


# ---- 首辞を複数並べる（首辞* 尾辞?）。首辞の数が少ないものが先、同じなら前から長い順 --------------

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

    assert len(cands(interp, "ydhmljjomjvfhae")) <= MAX_CANDIDATES + 10  # 首辞の候補＋平仮名・pure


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


# ---- tail が複数: 混ぜずに、並行して読む ---------------------------------------------------

def test_multiple_tails_are_read_in_parallel_not_mixed():
    c = compile_tables(Config(tail=["hiragana-hepburn", "katakana-hepburn"], pure=[]))
    it = Interpreter(c)
    cs = it.candidates("kana", Mode.HANWA)
    assert cs[:2] == ["かな", "カナ"]  # 首辞が 0 個の読みは、tail の順
    # 首辞のあとの尾辞も、表ごとに別々に読む（去る の る は、平仮名でも片仮名でも）
    g = it.candidates("giu", Mode.HANWA)
    assert "去う" in g and "去ウ" in g
    assert not any(t in g for t in ("去う" + "ウ", "去ウう"))  # 1つの尾辞の中で、表を混ぜない
    assert g.index("去う") < g.index("去ウ")  # 同じ首辞なら、tail の順


def test_multiple_tails_with_kanji_mode_and_duplicates():
    c = compile_tables(Config(tail=["hiragana-hepburn", "hiragana-hepburn"], pure=[]))
    cs = Interpreter(c).candidates("ai", Mode.HANWA)
    assert cs.count("あい") == 1  # 同じ読みは1つ
    assert Interpreter(c).candidates("ai", Mode.KANJI)[0] != "あい"
