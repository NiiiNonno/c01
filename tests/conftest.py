"""テスト用の設定。本物の倉頡表（同梱の cangjie5.csv）を使い、仮名表だけ利用者の方式を模したものを用意する。"""

from __future__ import annotations

import csv
from pathlib import Path

import pytest

from c01.config import Config as _Config
from c01.tables import compile_tables

VOWELS = "aiueo"

# 既定の設定は空（head が空なら直接入力）なので、テストでは、従来の既定の値を補って使う
TEST_DEFAULTS = {
    "head": ["cangjie5", "cangjie-supplement"],
    "tail": ["hiragana-hepburn"],
    "pure": ["katakana-hepburn"],
    "compound": ["default", "verbs", "adjectives"],
}


DEFAULT_MODES = """
[mode.default]
order = 0
name = "預"
description = "倉頡（常字少詞）–赫平・赫片"
head = ["cangjie5", "cangjie-supplement"]
tail = ["hiragana-hepburn"]
compound = ["default", "verbs", "adjectives"]
pure = ["katakana-hepburn"]

[mode.direct]
order = 1
name = "直"
head = []

[mode.blue]
order = 2
name = "蒼"
head = ["cangjie5", "cangjie-supplement"]
tail = []
compound = ["default", "verbs", "adjectives"]
pure = []
"""


def write_default_config(cfg_dir: Path, top: str = "", modes: str = DEFAULT_MODES) -> None:
    """テストでは、利用者の config.toml に、従来の既定の内容の mode（default・direct・blue）を置く。
    top は最上位の設定（mode の表より前に書く）、modes は [mode.*] の部分。"""
    cfg_dir.mkdir(parents=True, exist_ok=True)
    (cfg_dir / "config.toml").write_text(top + "\n" + modes, encoding="utf-8")


def Config(**kw) -> _Config:  # noqa: N802 - テストでは Config(...) と同じように使う
    return _Config(**{**TEST_DEFAULTS, **kw})

# 利用者の例文の打鍵に合わせた仮名表: は行が f、し は si、ー は -
USER_ROWS = {
    "": "あいうえお",
    "k": "かきくけこ", "s": "さしすせそ", "t": "たちつてと", "n": "なにぬねの",
    "f": "はひふへほ", "m": "まみむめも", "r": "らりるれろ",
    "g": "がぎぐげご", "z": "ざじずぜぞ", "d": "だぢづでど",
    "b": "ばびぶべぼ", "p": "ぱぴぷぺぽ",
}


def user_hira_rows():
    rows = []
    for cons, kana in USER_ROWS.items():
        for v, k in zip(VOWELS, kana):
            rows.append((cons + v, k, ""))
    rows += [("ya", "や", ""), ("yu", "ゆ", ""), ("yo", "よ", ""), ("wa", "わ", ""), ("wo", "を", "")]
    rows += [("n'", "ん", ""), ("n", "ん", "")]
    rows += [("lya", "ゃ", ""), ("lyu", "ゅ", ""), ("lyo", "ょ", ""), ("ltu", "っ", "")]
    rows += [(c + c, "っ", c) for c in "ksptgzdbf"]
    return rows


def user_kata_rows():
    def to_kata(s):
        return "".join(chr(ord(c) + 0x60) if "ぁ" <= c <= "ゖ" else c for c in s)

    rows = [(k, to_kata(o), n) for k, o, n in user_hira_rows()]
    rows.append(("-", "ー", ""))  # 長音は片仮名用だけ
    for pre, base in (("ky", "き"), ("sy", "し"), ("ty", "ち"), ("ny", "に"), ("fy", "ひ"), ("my", "み"), ("ry", "り")):
        for v, small in (("a", "ゃ"), ("u", "ゅ"), ("o", "ょ")):
            rows.append((pre + v, to_kata(base + small), ""))
    return rows


def write_csv(path: Path, rows, header: str = "") -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="") as f:
        if header:
            f.write(header + "\n")
        csv.writer(f, lineterminator="\n").writerows(rows)


@pytest.fixture(scope="session")
def user_data(tmp_path_factory) -> Path:
    d = tmp_path_factory.mktemp("c01data")
    write_csv(d / "tail/hiragana-user.csv", user_hira_rows(), "# テスト用")
    write_csv(d / "tail/katakana-user.csv", user_kata_rows(), "# テスト用")
    write_csv(d / "pure/katakana-user.csv", user_kata_rows(), "# テスト用")
    # 首辞となる平仮名のリスト（は・の・で だけ。ほかの仮名は z で選ぶ）
    (d / "compound").mkdir(parents=True, exist_ok=True)
    (d / "compound/user_kana.txt").write_text("; テスト用\n[!仮名の首辞]\nは\nの\nで\n", encoding="utf-8")
    return d


@pytest.fixture(autouse=True)
def isolated_dirs(tmp_path, monkeypatch, user_data):
    """利用者の設定・キャッシュは一時フォルダ（設定には、従来の既定の内容の default だけ置く）。データ置き場だけ上のテスト用表を指す。"""
    write_default_config(tmp_path / "config")
    monkeypatch.setenv("C01_CONFIG_DIR", str(tmp_path / "config"))
    monkeypatch.setenv("C01_CACHE_DIR", str(tmp_path / "cache"))
    monkeypatch.setenv("C01_DATA_DIR", str(user_data))


@pytest.fixture(scope="session")
def user_cfg() -> Config:
    return Config(tail="hiragana-user", pure=["katakana-user"], compound=["user_kana"])


def _compile_with_data(cfg: Config, data_dir: Path):
    # session スコープでは autouse の monkeypatch が使えないので、環境変数を直接立てる
    import os

    old = os.environ.get("C01_DATA_DIR")
    os.environ["C01_DATA_DIR"] = str(data_dir)
    try:
        return compile_tables(cfg)
    finally:
        if old is None:
            del os.environ["C01_DATA_DIR"]
        else:
            os.environ["C01_DATA_DIR"] = old


@pytest.fixture(scope="session")
def user_compiled(user_cfg, user_data):
    return _compile_with_data(user_cfg, user_data)


@pytest.fixture(scope="session")
def hepburn_compiled():
    return compile_tables(Config())


@pytest.fixture(scope="session")
def kanji_compiled():
    """漢字のみの設定（仮名の表なし）。"""
    return compile_tables(Config(tail=[], pure=[]))
