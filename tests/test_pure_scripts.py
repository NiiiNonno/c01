"""同梱の pure 表（ハングル・アイヌ語仮名）の読み取り。tools/gen_pure_scripts.py で作ったもの。"""

from __future__ import annotations

import pytest

from c01.config import Config
from c01.core import Interpreter, Mode
from c01.kana import parse_kana, parse_kana_loose
from c01.tables import compile_tables, load_romaji
from c01.config import BUNDLED_DATA


@pytest.fixture(scope="module")
def hangul():
    t = load_romaji(BUNDLED_DATA / "pure" / "hangul-romaja.csv")
    return t, max(map(len, t))


@pytest.fixture(scope="module")
def ainu():
    t = load_romaji(BUNDLED_DATA / "pure" / "ainu.csv")
    return t, max(map(len, t))


@pytest.mark.parametrize(
    "keys, text",
    [
        ("annyeonghaseyo", "안녕하세요"),
        ("hana", "하나"),  # 子音のあとに母音が続くと、その子音は次の音節の頭
        ("hanja", "한자"),
        ("hanga", "한가"),
        ("hang'a", "항아"),  # ' で ng を終わりに固定する
        ("hangug'eo", "한국어"),
        ("e'o", "에오"),  # eo（ㅓ）ではなく 에 + 오
        ("gamsahabnida", "감사합니다"),
        ("kkoch", "꽃"),
        ("dalg", "닭"),
        ("salm", "삶"),
    ],
)
def test_hangul(hangul, keys, text):
    table, maxlen = hangul
    assert parse_kana(table, maxlen, keys) == text


def test_hangul_unreadable_stays_as_typed(hangul):
    table, maxlen = hangul
    assert parse_kana(table, maxlen, "qq") is None
    assert parse_kana_loose(table, maxlen, "hanaq") == "하나q"


@pytest.mark.parametrize(
    "keys, text",
    [
        ("aynu", "アイヌ"),  # y はそのまま イ
        ("itak", "イタㇰ"),
        ("akor", "アコㇿ"),  # 終わりの r は母音（o）に合わせた小書き
        ("aka", "アカ"),  # 子音のあとに母音が続くと、その子音は次の音節の頭
        ("akka", "アㇰカ"),
        ("cep", "チェㇷ゚"),
        ("pirka", "ピㇼカ"),
        ("kamuy", "カムイ"),
        ("tu", "ト゚"),
        ("ahun", "アフㇴ"),
        ("us", "ウㇲ"),  # u のあとの s は ㇲ
    ],
)
def test_ainu(ainu, keys, text):
    table, maxlen = ainu
    assert parse_kana(table, maxlen, keys) == text


def test_can_be_used_as_pure_tables_and_picked_by_number():
    from c01.session import Key, Session

    cfg = Config(pure=["katakana-hepburn", "hangul-romaja", "ainu"])
    c = compile_tables(cfg)
    assert Interpreter(c).pure_choices("hana", Mode.HANWA) == [(0, "ハナ"), (1, "하나"), (2, "ハナ")]
    s = Session(c, cfg, Mode.HANWA)
    for ch in "hana":
        s.handle(Key(char=ch))
    s.handle(Key(name="Muhenkan"))
    s.handle(Key(char="1"))
    assert s.preedit == "하나"
    s.handle(Key(char="2"))
    assert s.preedit == "ハナ"


@pytest.fixture(scope="module")
def dubeolsik():
    t = load_romaji(BUNDLED_DATA / "pure" / "hangul-dubeolsik.csv")
    return t, max(map(len, t))


@pytest.mark.parametrize(
    "keys, text",
    [
        ("dkssud", "안녕"),
        ("dkssudgktpdy", "안녕하세요"),
        ("gksrmf", "한글"),
        ("gksrnrdj", "한국어"),
        ("gkdk", "하아"),  # 終わりの ㅇ のあとに母音が続くと、ㅇ は次の音節の頭（2ボル式と同じ）
        ("gkddk", "항아"),
        ("rhk", "과"),  # ㅗ + ㅏ = ㅘ
        ("rkqt", "값"),  # 二重の終わり ㅄ
        ("rkqtk", "갑사"),  # 母音が続くと ㅅ は次の音節の頭
        ("Rk", "까"),  # Shift: ㄲ
        ("QkRkr", "빠깍"),
        ("r", "ㄱ"),  # 組み立てられないキーは互換字母のまま
        ("dhu", "오ㅕ"),  # ㅗ と ㅕ は組み合わせない
        ("dhdu", "오여"),
    ],
)
def test_dubeolsik(dubeolsik, keys, text):
    table, maxlen = dubeolsik
    assert parse_kana(table, maxlen, keys) == text


def test_dubeolsik_can_be_picked_with_capital_keys():
    from c01.session import Key, Session

    cfg = Config(pure=["katakana-hepburn", "hangul-dubeolsik"])
    s = Session(compile_tables(cfg), cfg, Mode.HANWA)
    for ch in "Rk":
        s.handle(Key(char=ch, shift=ch.isupper()))
    assert s.buf == "Rk"
    s.handle(Key(name="Muhenkan"))
    s.handle(Key(char="1"))
    assert s.preedit == "까"
