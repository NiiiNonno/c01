"""設定（config）の一覧。モードキーで、この中を順に切り替える。ibus には依存しない。

config.toml（共通の設定と、configs の一覧）に、各設定ファイル（<名前>.toml。差だけを書く）を重ねたものが、
1つの設定になる。コンパイル済みの表は、設定ごとに別々に持ち、切り替えるときに初めて読む。
"""

from __future__ import annotations

from pathlib import Path

from .config import (
    Config,
    ConfigError,
    build_config,
    check_keys,
    default_config_path,
    find_config_file,
    read_toml,
)
from .tables import Compiled, current_fingerprint, load_or_compile


class ConfigSet:
    def __init__(self, path: str | Path | None = None):
        self.path = Path(path) if path else default_config_path()
        raw = read_toml(self.path) if self.path.exists() else {}
        check_keys(raw, self.path)
        self.raw = raw
        base = Config(**raw)
        base.normalize()
        if not base.configs:
            raise ConfigError(f"{self.path}: configs には設定の名前を1つ以上書いてください")
        self.ids: list[str] = list(base.configs)
        self.configs: list[Config] = [build_config(raw, i) for i in self.ids]
        self._compiled: dict[int, Compiled] = {}

    @classmethod
    def single(cls, cfg: Config, compiled: Compiled) -> "ConfigSet":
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
        """index 番目の設定のコンパイル済みの表。元の表が変わっていれば作り直す。"""
        i = index % len(self.configs)
        c = self._compiled.get(i)
        cfg = self.configs[i]
        if c is None or c.fingerprint != current_fingerprint(cfg):
            c = load_or_compile(cfg)
            self._compiled[i] = c
        return c

    def signature(self) -> tuple:
        """config.toml と、使っている設定ファイルの更新時刻。変わったら、読み直す。"""
        files = [self.path]
        for i in self.ids:
            try:
                files.append(find_config_file(i))
            except ConfigError:
                files.append(Path(f"(missing:{i})"))
        sig = []
        for p in files:
            try:
                sig.append((str(p), p.stat().st_mtime_ns))
            except OSError:
                sig.append((str(p), None))
        return tuple(sig)
