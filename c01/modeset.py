"""mode（モード）の一覧。モードキーで、この中を順に切り替える。ibus には依存しない。

config.toml の最上位の設定に、各 mode（[mode.<名前>] の表。差だけを書く）を重ねたものが、
1つの mode の設定（Config）になる。切り替える順は、各 mode の order で決まる（先頭が起動時）。
コンパイル済みの表は、mode ごとに別々に持ち、切り替えるときに初めて読む。
"""

from __future__ import annotations

from pathlib import Path

from .config import (
    Config,
    build_config,
    check_keys,
    default_config_path,
    read_modes,
    read_toml,
)
from .tables import Compiled, current_fingerprint, load_or_compile


class ModeSet:
    def __init__(self, path: str | Path | None = None):
        self.path = Path(path) if path else default_config_path()
        raw = read_toml(self.path) if self.path.exists() else {}
        check_keys(raw, self.path)
        self.raw = raw
        modes = read_modes(raw)
        self.ids: list[str] = list(modes)
        self.configs: list[Config] = [build_config(raw, i, m) for i, m in modes.items()]
        self._compiled: dict[int, Compiled] = {}

    @classmethod
    def single(cls, cfg: Config, compiled: Compiled) -> "ModeSet":
        """1つの設定とコンパイル済みの表から作る（テストなど）。"""
        self = cls.__new__(cls)
        self.path = Path("(single)")
        self.raw = {}
        self.ids = [cfg.id]
        self.configs = [cfg]
        self._compiled = {0: compiled}
        return self

    def __len__(self) -> int:
        return len(self.configs)

    def config(self, index: int) -> Config:
        return self.configs[index % len(self.configs)]

    def compiled(self, index: int) -> Compiled:
        """index 番目の mode のコンパイル済みの表。元の表が変わっていれば作り直す。"""
        i = index % len(self.configs)
        c = self._compiled.get(i)
        cfg = self.configs[i]
        if c is None or c.fingerprint != current_fingerprint(cfg):
            c = load_or_compile(cfg)
            self._compiled[i] = c
        return c

    def signature(self) -> tuple:
        """config.toml の更新時刻。変わったら、読み直す。"""
        try:
            return ((str(self.path), self.path.stat().st_mtime_ns),)
        except OSError:
            return ((str(self.path), None),)
