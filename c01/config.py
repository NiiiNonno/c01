"""設定ファイル（TOML）とデータ置き場の解決。"""

from __future__ import annotations

import os
import tomllib
from dataclasses import dataclass, field, fields
from pathlib import Path

PKG_DIR = Path(__file__).resolve().parent
BUNDLED_DATA = PKG_DIR / "data"

SCRIPT_NAMES = ("all", "trad", "simp", "shin")

def _env_dir(env: str, xdg_env: str, xdg_default: str) -> Path:
    if os.environ.get(env):
        return Path(os.environ[env]).expanduser()
    base = os.environ.get(xdg_env)
    root = Path(base) if base else Path.home() / xdg_default
    return root / "c01"


def user_config_dir() -> Path:
    return _env_dir("C01_CONFIG_DIR", "XDG_CONFIG_HOME", ".config")


def user_data_dir() -> Path:
    return _env_dir("C01_DATA_DIR", "XDG_DATA_HOME", ".local/share")


def cache_dir() -> Path:
    return _env_dir("C01_CACHE_DIR", "XDG_CACHE_HOME", ".cache")


def default_config_path() -> Path:
    return user_config_dir() / "config.toml"


class ConfigError(Exception):
    pass


@dataclass
class Config:
    # mode（モード）の名前と説明（mode の表に書く。名前は、書かなければ mode の名前）
    name: str = field(default="", metadata={"internal": True})
    description: str = field(default="", metadata={"internal": True})
    # head: 首辞になる字の表（data/head/<名前>.csv）。倉頡表・追加字。左から順に優先される。
    #   空（既定）なら、直接入力（キーをそのままアプリに渡す。表は読み込まない）
    head: list[str] = field(default_factory=list)
    # tail: 尾辞（首辞のあとに続く仮名）の表（data/tail/<名前>.csv）。複数書ける（混ぜずに、並行して読む）。
    #   平仮名の表なら和漢混淆、片仮名の表なら和漢混淆（片）になる。見つからなければ data/pure/ も探す
    tail: list[str] = field(default_factory=list)
    # pure: 単独で構成するもの（data/pure/<名前>.csv）。片仮名など。いつも最低優先度の候補として並行して変換される。無変換キー（pure_keys）で選んで確定できる。
    #   見つからなければ data/tail/ も探す
    pure: list[str] = field(default_factory=list)
    # compound: 複合首辞のリスト（data/compound/<名前>.txt。セクション形式）。熟語・活用語・助詞つきの語・首辞となる仮名。左から順に優先される
    compound: list[str] = field(default_factory=list)
    # data/symbols/<名前>.csv
    symbols: str = "default"
    # 文字の分類表（繁体・簡体・新字体の判定用）: data/variants/<名前>.csv。空なら未使用
    variants: str = ""
    # all / trad / simp / shin
    script: str = "all"
    # latin: 打ったアルファベットのまま / map: preedit_map の表で置き換える
    preedit: str = "latin"
    preedit_map: str = "cangjie5"
    # エラー音の音声ファイル（空なら鳴らさない）
    error_sound: str = "error_sound.wav"
    # 候補窓の1ページの件数（数字キー 0〜9 で選ぶので 10 まで）
    page_size: int = 10
    # 首辞の後ろに尾辞が続く候補で、1つの打鍵長につき出す字の最大数（全体が1字で読める候補には効かない）
    max_split_kanji: int = 3
    # モードを順に切り替えるキー
    mode_keys: list[str] = field(default_factory=lambda: ["ctrl+shift+m"])
    # pure（片仮名など）で確定するキー。押すたびに、次の pure の表に替わる。無変換など、名前つきのキー
    pure_keys: list[str] = field(default_factory=lambda: ["Muhenkan"])
    # 真なら、読めない文字があっても、その表を飛ばさず、打ったままの文字で残す（kataqana → カタqアナ。
    #   押す回数が表ごとに決まる）。偽なら、全部読めた表だけが並ぶ（押す回数が打鍵で変わる）
    pure_force: bool = True
    # 読み込み時の注意・設定のファイル名（設定ファイルの項目ではない）
    notes: list[str] = field(default_factory=list, metadata={"internal": True})
    # この設定の mode の名前（キャッシュのファイル名にも使う）
    id: str = field(default="default", metadata={"internal": True})

    def __post_init__(self) -> None:
        self.normalize()

    def normalize(self) -> None:
        """tail・pure・head・compound は、1つだけなら文字列でも書ける。"""
        for name in ("tail", "pure", "head", "compound"):
            v = getattr(self, name)
            if isinstance(v, str):
                setattr(self, name, [v] if v else [])

    @property
    def direct(self) -> bool:
        """head が空なら直接入力。"""
        return not self.head

    def validate(self) -> None:
        self.normalize()
        if not self.name:
            self.name = self.id
        if self.direct:
            return  # 直接入力（head が空）は、表を使わない
        if self.script not in SCRIPT_NAMES:
            raise ConfigError(f"script は {SCRIPT_NAMES} のどれか: {self.script!r}")
        if self.preedit not in ("latin", "map"):
            raise ConfigError(f"preedit は latin か map: {self.preedit!r}")
        if not 1 <= self.page_size <= 10:
            raise ConfigError("page_size は 1〜10")
        if not isinstance(self.pure_force, bool):
            raise ConfigError("pure_force は true か false")
        if self.max_split_kanji < 1:
            raise ConfigError("max_split_kanji は 1 以上")


def read_toml(p: Path) -> dict:
    try:
        with open(p, "rb") as f:
            return tomllib.load(f)
    except tomllib.TOMLDecodeError as e:
        raise ConfigError(f"{p}: {e}") from e


# mode の表だけに書ける項目（config.toml の最上位には書けない）
MODE_KEYS = {"name", "description", "order"}


def _known_keys() -> set[str]:
    """config.toml の最上位に書ける項目（設定の項目）。"""
    return {f.name for f in fields(Config) if not f.metadata.get("internal")}


def bundled_modes() -> dict[str, dict]:
    """同梱の mode（c01/data/modes.toml の [mode.*]）。"""
    p = BUNDLED_DATA / "modes.toml"
    return dict(read_toml(p).get("mode", {})) if p.exists() else {}


def check_keys(raw: dict, p: Path) -> None:
    """config.toml の中身の検査。mode の表の中身は、mode ごとに検査する。"""
    if "configs" in raw:
        raise ConfigError(
            f"{p}: configs は廃止しました。mode（モード）は [mode.<名前>] の表に書き、"
            "順序は各 mode の order で決めます"
        )
    if "mode" in raw and not isinstance(raw["mode"], dict):
        raise ConfigError(
            f"{p}: mode は表です。[mode.<名前>] のように、mode ごとに書いてください（mode = \"…\" は廃止しました）"
        )
    unknown = set(raw) - _known_keys() - {"mode"}
    if unknown:
        raise ConfigError(f"{p}: 未知の設定項目 {sorted(unknown)}（使えるのは {sorted(_known_keys())} と [mode.<名前>]）")
    for mid, m in raw.get("mode", {}).items():
        if not isinstance(m, dict):
            raise ConfigError(f"{p}: mode.{mid} は表です")
        bad = set(m) - _known_keys() - MODE_KEYS
        if bad:
            raise ConfigError(f"{p}: mode.{mid} に未知の項目 {sorted(bad)}（使えるのは {sorted(_known_keys() | MODE_KEYS)}）")
        if not isinstance(m.get("order", 0), (int, float)) or isinstance(m.get("order"), bool):
            raise ConfigError(f"{p}: mode.{mid} の order は数")


def read_modes(raw: dict) -> dict[str, dict]:
    """有効な mode を、切り替える順（order の小さい順。order が無いものは最後、書いた順）に。
    config.toml に [mode.*] が1つも無ければ、同梱の mode。"""
    modes = dict(raw.get("mode") or bundled_modes())
    if not modes:
        raise ConfigError("mode が1つもありません。[mode.<名前>] を書いてください")
    inf = float("inf")
    return dict(sorted(modes.items(), key=lambda kv: kv[1].get("order", inf)))


def build_config(base_raw: dict, mode_id: str, mode_raw: dict) -> Config:
    """config.toml の設定（base_raw）に、mode の表（mode_raw）を重ねた設定。"""
    merged = {k: v for k, v in base_raw.items() if k != "mode"}
    merged.update({k: v for k, v in mode_raw.items() if k != "order"})
    cfg = Config(**merged)
    cfg.id = mode_id
    cfg.normalize()
    cfg.validate()
    return cfg


def load_config(path: str | os.PathLike | None = None, mode_id: str | None = None) -> Config:
    """config.toml を読み、mode（なければ先頭の mode）の設定を返す。"""
    p = Path(path) if path else default_config_path()
    raw = read_toml(p) if p.exists() else {}
    check_keys(raw, p)
    modes = read_modes(raw)
    mid = mode_id or next(iter(modes))
    if mid not in modes:
        raise ConfigError(f"mode {mid!r} がありません（あるのは {', '.join(modes)}）")
    return build_config(raw, mid, modes[mid])


_OTHER_DIR = {"tail": "pure", "pure": "tail"}


def find_romaji(kind: str, name: str) -> Path:
    """仮名の表（kind は tail か pure）。自分のディレクトリに無ければ、相手のディレクトリも探す。"""
    try:
        return find_data(f"{kind}/{name}.csv")
    except FileNotFoundError as first:
        other = _OTHER_DIR[kind]
        try:
            return find_data(f"{other}/{name}.csv")
        except FileNotFoundError:
            raise first from None


def find_data(rel: str) -> Path:
    """利用者のデータ置き場を先に、なければ同梱のデータから探す。"""
    tried = []
    for root in (user_data_dir(), BUNDLED_DATA):
        p = root / rel
        tried.append(str(p))
        if p.exists():
            return p
    raise FileNotFoundError(f"{rel} が見つかりません。探した場所: {', '.join(tried)}")


def list_choices(subdir: str) -> list[str]:
    """設定で選べる名前の一覧（同名は1つ。利用者の分も入る）。"""
    names: set[str] = set()
    for root in (user_data_dir(), BUNDLED_DATA):
        d = root / subdir
        if not d.is_dir():
            continue
        for e in d.iterdir():
            if e.is_dir():
                names.add(e.name)
            elif e.suffix in (".csv", ".txt") and e.stem.lower() != "readme":
                names.add(e.stem)
    return sorted(names)
