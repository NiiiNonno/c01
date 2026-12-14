from __future__ import annotations

import pytest

from c01.config import ConfigError, load_config
from conftest import Config
from c01.core import Interpreter
from c01.importer import import_cangjie5_txt
from c01.sections import SectionError, load_sections
from c01.tables import (
    TableError,
    compile_tables,
    current_fingerprint,
    load_cangjie,
    load_or_compile,
    load_romaji,
)
from conftest import write_csv


# ---- romaji ------------------------------------------------------------

def test_romaji_three_columns_and_comments(tmp_path):
    p = tmp_path / "r.csv"
    p.write_text("# コメント\n\nka,か\nkk,っ,k\n", encoding="utf-8")
    t = load_romaji(p)
    assert t == {"ka": ("か", ""), "kk": ("っ", "k")}


def test_romaji_rejects_remainder_not_shorter(tmp_path):
    p = tmp_path / "r.csv"
    p.write_text("k,っ,k\n", encoding="utf-8")
    with pytest.raises(TableError):
        load_romaji(p)


def test_romaji_later_row_wins(tmp_path):
    p = tmp_path / "r.csv"
    p.write_text("ka,か\nka,カ\n", encoding="utf-8")
    assert load_romaji(p)["ka"][0] == "カ"


# ---- 倉頡 --------------------------------------------------------------

def test_cangjie_order_dedupe_and_first(tmp_path):
    a = tmp_path / "a.csv"
    b = tmp_path / "b.csv"
    a.write_text("日,a\n曰,a\n日,a\n", encoding="utf-8")
    b.write_text("甲,a,first\n乙,a\n", encoding="utf-8")
    t = load_cangjie([a, b])
    assert t["a"] == ["甲", "日", "曰", "乙"]


def test_bundled_tables_have_expected_codes(hepburn_compiled):
    h = hepburn_compiled.heads
    assert h["hdi"][0] == "私"
    assert h["oiar"][0] == "倉"
    assert h["a"][0] == "日"
    assert "々" in h["ni"] and "ヶ" in h["oh"]  # 追加表の分
    assert any("z" in code for code in h)  # z を含むコードも除いていない


def test_symbol_keys_overlapping_input_keys_are_dropped(hepburn_compiled):
    # '-' や z など、打鍵に使う文字は記号テーブルに書いても無視される
    assert "," in hepburn_compiled.symbols
    assert "-" not in hepburn_compiled.symbols
    assert "z" in hepburn_compiled.buffer_chars and "-" in hepburn_compiled.buffer_chars


def test_bundled_compound_lists_compile_without_warnings(hepburn_compiled):
    assert hepburn_compiled.warnings == []
    texts = {e[0] for entries in hepburn_compiled.compound.values() for e in entries}
    assert {"倉頡", "去る", "去っ", "真ん中", "ラ行", "その他", "による", "によっ"} <= texts


# ---- セクション形式 ------------------------------------------------------

def _sec(tmp_path, body):
    p = tmp_path / "t.txt"
    p.write_text(body, encoding="utf-8")
    return load_sections(p)


def test_section_basic(tmp_path):
    items = _sec(tmp_path, "; 注釈\n[甲]\n日\n木\n[助詞]\nは\nが\n[く]\n()\nか\nき\n"
                 "[!A]\n(甲)(助詞)\n必ず\n[!B]\n咲(く)\n")
    assert [(l, t) for _, l, t, _ in items] == [
        ("A", "日は"), ("A", "日が"), ("A", "木は"), ("A", "木が"), ("A", "必ず"),
        ("B", "咲"), ("B", "咲か"), ("B", "咲き"),
    ]


def test_section_nesting_and_predefined(tmp_path):
    items = _sec(tmp_path, "[a]\nい\n[b]\n(a)\nう\n[!X]\n(OPEN)(b)(CLOSE)\n")
    assert [t for _, _, t, _ in items] == ["(い)", "(う)"]


@pytest.mark.parametrize(
    "body, msg",
    [
        ("[!X]\n(無い)\n", "定義されていません"),  # 未定義
        ("[!X]\n(a)\n[a]\nい\n", "定義されていません"),  # 先に参照
        ("[a]\nい\n[a]\nう\n", "すでに定義"),
        ("[OPEN]\nx\n", "定義済み"),
        ("い\n[a]\n", "より前"),
        ("[!X]\n咲(く\n", "括弧"),
    ],
)
def test_section_errors(tmp_path, body, msg):
    with pytest.raises(SectionError, match=msg):
        _sec(tmp_path, body)


def test_references_do_not_cross_files(tmp_path, monkeypatch):
    monkeypatch.setenv("C01_DATA_DIR", str(tmp_path))
    (tmp_path / "compound").mkdir()
    (tmp_path / "compound/a.txt").write_text("[甲]\n日\n", encoding="utf-8")
    (tmp_path / "compound/b.txt").write_text("[!X]\n(甲)は\n", encoding="utf-8")
    with pytest.raises(TableError, match="定義されていません"):
        compile_tables(Config(compound=["a", "b"]))


def test_bundled_classes_do_not_make_nonexistent_forms(hepburn_compiled):
    texts = {e[0] for entries in hepburn_compiled.compound.values() for e in entries}
    assert {"見る", "見れ", "見ろ"} <= texts
    assert not texts & {"見り", "見っ", "見ら"}  # 一段活用の型には無い形
    assert {"去り", "去っ", "老いる", "悲しい", "日は", "木では", "いらっしゃい"} <= texts


# ---- 字種の絞り込み ------------------------------------------------------

def _mini(tmp_path, monkeypatch, **extra):
    monkeypatch.setenv("C01_DATA_DIR", str(tmp_path))
    write_csv(tmp_path / "head/mini.csv", [("日", "a"), ("倉", "oiar"), ("仓", "oiar")])
    return Config(head=["mini"], compound=[], **extra)


def test_script_filter_with_variants(tmp_path, monkeypatch):
    # 「倉」を繁体字扱い、「仓」を簡体字扱いにしてみる
    write_csv(tmp_path / "variants/t.csv", [("倉", "trad"), ("仓", "simp")])
    cfg = _mini(tmp_path, monkeypatch, variants="t", script="trad")
    c = compile_tables(cfg)
    assert c.heads["oiar"] == ("倉",) and c.heads["a"] == ("日",)
    cfg.script = "simp"
    assert compile_tables(cfg).heads["oiar"] == ("仓",)
    cfg.script = "all"
    assert compile_tables(cfg).heads["oiar"] == ("倉", "仓")


def test_script_filter_also_filters_compound_entries(tmp_path, monkeypatch):
    write_csv(tmp_path / "variants/t.csv", [("倉", "trad"), ("仓", "simp")])
    cfg = _mini(tmp_path, monkeypatch, variants="t", script="simp")
    (tmp_path / "compound").mkdir()
    (tmp_path / "compound/j.txt").write_text("[!x]\n倉日\n仓日\n", encoding="utf-8")
    cfg.compound = ["j"]
    c = compile_tables(cfg)
    assert [e[0] for e in c.compound["oiara"]] == ["仓日"]


def test_script_without_variants_warns_and_keeps_all():
    c = compile_tables(Config(script="trad"))
    assert any("variants" in w for w in c.warnings)
    assert "倉" in c.heads["oiar"]


# ---- コンパイルのキャッシュ ------------------------------------------------

def test_compile_cache_reused_and_invalidated(tmp_path, monkeypatch):
    cfg = _mini(tmp_path, monkeypatch)
    c1 = load_or_compile(cfg)
    assert c1.fingerprint == current_fingerprint(cfg)
    assert load_or_compile(cfg).fingerprint == c1.fingerprint
    write_csv(tmp_path / "head/mini.csv", [("日", "a"), ("月", "b")])  # サイズが変わる
    assert current_fingerprint(cfg) != c1.fingerprint
    assert load_or_compile(cfg).heads["b"] == ("月",)


def test_compound_list_change_invalidates_cache(tmp_path, monkeypatch):
    cfg = _mini(tmp_path, monkeypatch)
    (tmp_path / "compound").mkdir()
    (tmp_path / "compound/j.txt").write_text("倉日\n", encoding="utf-8")
    cfg.compound = ["j"]
    fp = current_fingerprint(cfg)
    (tmp_path / "compound/j.txt").write_text("倉日\n日日\n", encoding="utf-8")
    assert current_fingerprint(cfg) != fp


def test_user_table_overrides_bundled(tmp_path, monkeypatch):
    monkeypatch.setenv("C01_DATA_DIR", str(tmp_path))
    write_csv(tmp_path / "head/cangjie-supplement.csv", [("々", "xyz")])  # 同梱の custom.csv を置き換える
    c = compile_tables(Config())
    assert c.heads["xyz"] == ("々",)
    assert "々" not in c.heads.get("ni", ())  # 同梱の割り当ては使われない


def test_compound_priority_follows_list_order(tmp_path, monkeypatch):
    cfg = _mini(tmp_path, monkeypatch)
    (tmp_path / "compound").mkdir()
    (tmp_path / "compound/x.txt").write_text("[!x]\n倉\n", encoding="utf-8")
    (tmp_path / "compound/y.txt").write_text("[!x]\n仓\n", encoding="utf-8")
    cfg.compound = ["x", "y"]
    assert [e[0] for e in compile_tables(cfg).compound["oiar"]] == ["倉", "仓"]
    cfg.compound = ["y", "x"]
    assert [e[0] for e in compile_tables(cfg).compound["oiar"]] == ["仓", "倉"]


def test_head_priority_follows_list_order(tmp_path, monkeypatch):
    monkeypatch.setenv("C01_DATA_DIR", str(tmp_path))
    write_csv(tmp_path / "head/p.csv", [("日", "a")])
    write_csv(tmp_path / "head/q.csv", [("曰", "a")])
    assert compile_tables(Config(head=["p", "q"], compound=[])).heads["a"] == ("日", "曰")
    assert compile_tables(Config(head=["q", "p"], compound=[])).heads["a"] == ("曰", "日")


def test_unmakeable_entries_warn_and_are_skipped(tmp_path, monkeypatch):
    cfg = _mini(tmp_path, monkeypatch)
    (tmp_path / "compound").mkdir()
    (tmp_path / "compound/j.txt").write_text("[!x]\n日月\n日\n", encoding="utf-8")  # 月 は表に無い
    cfg.compound = ["j"]
    c = compile_tables(cfg)
    assert [e[0] for e in c.compound["a"]] == ["日"]
    assert any("日月" in w for w in c.warnings)


# ---- 設定 --------------------------------------------------------------

# NiiiNonno> 開発期間中は`config.py`を弄ることになるので、一旦テストから除外
# def test_config_defaults_when_file_missing():
#     cfg = load_config()
#     assert cfg.mode == "hanwa" and cfg.tail == "hiragana-hepburn" and cfg.pure == ["katakana-hepburn"]
#     assert cfg.head == ["cangjie5"]
#     assert cfg.compound == ["default"]


def test_old_config_keys_are_now_errors(tmp_path):
    p = tmp_path / "c.toml"
    p.write_text('romaji = "a"\n', encoding="utf-8")
    with pytest.raises(ConfigError):
        load_config(p)


def test_config_reads_toml(tmp_path):
    p = tmp_path / "c.toml"
    p.write_text(
        'page_size = 5\nerror_sound = "/x/e.wav"\n'
        '[mode.later]\norder = 2\nname = "後"\ntail = ["hiragana-hepburn"]\nhead = ["cangjie5"]\n'
        '[mode.first]\norder = 1\nname = "先"\ntail = []\nhead = ["cangjie5"]\n',
        encoding="utf-8",
    )
    cfg = load_config(p)  # order が最も小さい mode
    assert (cfg.id, cfg.name, cfg.tail, cfg.page_size, cfg.error_sound) == ("first", "先", [], 5, "/x/e.wav")
    assert load_config(p, "later").tail == ["hiragana-hepburn"]
    with pytest.raises(ConfigError):
        load_config(p, "nowhere")


@pytest.mark.parametrize(
    "body",
    [
        'mode = "default"', 'configs = ["default"]', 'head = ["cangjie5"]\npage_size = 0',
        'head = ["cangjie5"]\nscript = "x"', "zzz = 1", "= broken", "name = \"x\"", "[mode.a]\nzzz = 1", "[mode.a]\norder = true",
    ],
)
def test_config_rejects_bad_values(tmp_path, body):
    p = tmp_path / "c.toml"
    p.write_text(body + "\n", encoding="utf-8")
    with pytest.raises(ConfigError):
        load_config(p)


# ---- 取り込み ------------------------------------------------------------

def test_import_cangjie5_txt(tmp_path):
    src = tmp_path / "Cangjie5.txt"
    src.write_text(
        "標註：\n漢字\t倉頡碼\t標註\n------\n日\ta\n曰\ta\n〇\tzxab\n倉\toiar\t[O]\n\n",
        encoding="utf-8",
    )
    dst = tmp_path / "out" / "c.csv"
    kept, skipped = import_cangjie5_txt(src, dst)
    assert kept == 4 and skipped >= 1  # z で始まる特殊コードも残す
    t = load_cangjie([dst])
    assert t == {"a": ["日", "曰"], "zxab": ["〇"], "oiar": ["倉"]}


# ---- 五筆・嘸蝦米・大易 などの取り込み ---------------------------------------------

def test_import_rime_dict_keeps_single_chars_by_weight(tmp_path):
    from c01.importer import import_rime_dict

    src = tmp_path / "w.dict.yaml"
    src.write_text(
        "---\nname: w\ncolumns:\n  - text\n  - code\n  - weight\n  - stem\n...\n"
        "式\taa\t10\n寸\taa\t30\n#工\taa\t99\n真っ当\taa\t5\n日本\tjb\t5\n鑫\taaa\t1\n只\tzz\t1\n",
        encoding="utf-8",
    )
    dst = tmp_path / "w.csv"
    kept, skipped = import_rime_dict(src, dst)
    assert (kept, skipped) == (4, 2)  # 詞2つを飛ばす（# の行は数えない）
    rows = [l for l in dst.read_text(encoding="utf-8").splitlines() if not l.startswith("#")]
    assert rows == ["寸,aa", "式,aa", "鑫,aaa", "只,zz"]  # 重みの大きい順


def test_import_fcitx_table_keeps_single_chars_in_table_order(tmp_path):
    from c01.importer import import_fcitx_table

    src = tmp_path / "t.txt"
    src.write_text("[Hints]\nx=1\n[数据]\n,. 世\n,. 日\nab 日本\nzz 乙\nac 山\n", encoding="utf-8")
    dst = tmp_path / "t.csv"
    kept, skipped = import_fcitx_table(src, dst)
    assert (kept, skipped) == (4, 1)
    import csv

    rows = [r for r in csv.reader(dst.read_text(encoding="utf-8").splitlines()) if r and not r[0].startswith("#")]
    assert rows == [["世", ",."], ["日", ",."], ["山", "ac"], ["乙", "zz"]]  # 記号を含むコードもそのまま残る


def test_bundled_wubi86_loads():
    c = compile_tables(Config(head=["wubi86"]))
    it = Interpreter(c)
    assert it.candidates("q")[0] == "我"
    assert it.candidates("tcy")[0] == "私"


def test_bundled_dayi3_loads():
    c = compile_tables(Config(head=["dayi3"], symbols="ascii"))
    assert {"&", ",", "1"} <= c.buffer_chars  # 数字・記号も打鍵になる
    it = Interpreter(c)
    assert it.candidates("&1")[0] == "言"


def test_import_keeps_z_codes(tmp_path):
    from c01.importer import import_fcitx_table

    src = tmp_path / "t.txt"
    src.write_text("[Data]\nzz 乙\nab 日\n", encoding="utf-8")
    kept, _ = import_fcitx_table(src, tmp_path / "t.csv")
    assert kept == 2


def test_z_is_an_ordinary_key_in_every_table():
    for head in ("cangjie5", "wubi86", "dayi3"):
        c = compile_tables(Config(head=[head], symbols="ascii"))
        assert "z" in c.buffer_chars
        assert any("z" in code for code in c.heads)  # z を含むコードも除いていない
    c = compile_tables(Config(head=["dayi3"], symbols="ascii"))
    assert Interpreter(c).candidates("&z")[0] == "心"


def test_error_sound_relative_path_is_searched_in_data_dirs(tmp_path, monkeypatch):
    from c01 import sound

    d = tmp_path / "data"
    d.mkdir()
    (d / "my.wav").write_bytes(b"x")
    monkeypatch.setenv("C01_DATA_DIR", str(d))
    monkeypatch.chdir(tmp_path / "..")  # 作業フォルダには頼らない
    assert sound.resolve("my.wav") == d / "my.wav"
    assert sound.resolve(str(d / "my.wav")) == d / "my.wav"
    assert sound.resolve("error_sound.wav").name == "error_sound.wav"  # 同梱のもの
    assert sound.resolve("no_such.wav") is None


def test_fullwidth_space_can_be_a_head_character(tmp_path, monkeypatch):
    """全角空白 U+3000 は空行ではなく、1文字の字として読む。"""
    monkeypatch.setenv("C01_DATA_DIR", str(tmp_path))
    from conftest import write_csv
    from c01.tables import load_cangjie

    write_csv(tmp_path / "h.csv", [("　", "zxaa"), ("a", "b")])
    assert load_cangjie([tmp_path / "h.csv"]) == {"zxaa": ["　"], "b": ["a"]}


def test_kana_script_char_in_head_table_is_typed_as_a_head(tmp_path, monkeypatch):
    """ヶ は片仮名の字種だが、片仮名表では打てない。首辞の表にあれば、首辞として打てる。"""
    monkeypatch.setenv("C01_DATA_DIR", str(tmp_path))
    from conftest import write_csv
    from c01.config import Config
    from c01.tables import compile_tables

    write_csv(tmp_path / "tail/mini.csv", [("ka", "か")])
    write_csv(tmp_path / "head/mini.csv", [("ヶ", "oh"), ("月", "b")])
    (tmp_path / "compound").mkdir()
    (tmp_path / "compound/m.txt").write_text("[@x]\nヶ月\n", encoding="utf-8")
    c = compile_tables(Config(tail="mini", pure=[], head=["mini"], compound=["m"]))
    assert list(c.compound) == ["ohb"] and not c.warnings


# ---- tail と pure は、見つからなければ相手のディレクトリも探す / tail は複数 ------------------------

def test_tail_and_pure_fall_back_to_the_other_directory(tmp_path, monkeypatch):
    from conftest import write_csv
    from c01.config import find_romaji

    monkeypatch.setenv("C01_DATA_DIR", str(tmp_path))
    write_csv(tmp_path / "pure/only-in-pure.csv", [("ka", "カ")])
    write_csv(tmp_path / "tail/only-in-tail.csv", [("ka", "か")])
    assert find_romaji("tail", "only-in-pure") == tmp_path / "pure/only-in-pure.csv"
    assert find_romaji("pure", "only-in-tail") == tmp_path / "tail/only-in-tail.csv"
    # 自分のディレクトリにあれば、そちらが先
    write_csv(tmp_path / "pure/dup.csv", [("ka", "P")])
    write_csv(tmp_path / "tail/dup.csv", [("ka", "T")])
    assert find_romaji("tail", "dup") == tmp_path / "tail/dup.csv"
    assert find_romaji("pure", "dup") == tmp_path / "pure/dup.csv"
    with pytest.raises(FileNotFoundError):
        find_romaji("tail", "nowhere")


def test_bundled_pure_table_can_be_used_as_tail_and_vice_versa():
    c = compile_tables(Config(tail=["hangul-romaja"], pure=["hiragana-hepburn"], head=["cangjie5"], compound=[]))
    assert len(c.tails) == 1 and "han" in c.tails[0]  # tail の指定を pure/ から見つけた
    assert "ka" in c.pures[0]  # pure の指定を tail/ から見つけた


def test_tail_accepts_a_single_string_or_a_list():
    assert Config(tail="hiragana-hepburn").tail == ["hiragana-hepburn"]
    assert Config(tail=["a", "b"]).tail == ["a", "b"]


def test_tail_list_in_toml(tmp_path):
    from c01.config import load_config

    p = tmp_path / "c.toml"
    p.write_text('tail = ["hiragana-hepburn", "katakana-hepburn"]\n[mode.m]\n', encoding="utf-8")
    assert load_config(p).tail == ["hiragana-hepburn", "katakana-hepburn"]
    p.write_text('tail = "katakana-hepburn"\n[mode.m]\n', encoding="utf-8")
    assert load_config(p).tail == ["katakana-hepburn"]
    p.write_text('tail = []\n[mode.m]\n', encoding="utf-8")
    assert load_config(p).tail == []  # 空でもよい（仮名を使わない設定）
