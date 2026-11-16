"""エラー音を鳴らす。設定した音声ファイルを、入っているプレイヤーで再生する。"""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

from .config import BUNDLED_DATA, PKG_DIR, user_config_dir, user_data_dir

_PLAYERS = (
    ("pw-play", []),
    ("paplay", []),
    ("aplay", ["-q"]),
    ("ffplay", ["-nodisp", "-autoexit", "-loglevel", "quiet"]),
)


def resolve(path: str) -> Path | None:
    """設定の音声ファイルのパスを実際のファイルにする。見つからなければ None。

    絶対パス（~ も可）はそのまま。相対パスは、次の場所を順に探す（ibus の作業フォルダには頼らない）:
    利用者のデータ置き場（~/.local/share/c01/）、設定のフォルダ（~/.config/c01/）、同梱のデータ（c01/data/）、c01 のフォルダ。
    """
    p = Path(path).expanduser()
    if p.is_absolute():
        return p if p.is_file() else None
    for root in (user_data_dir(), user_config_dir(), BUNDLED_DATA, PKG_DIR):
        q = root / p
        if q.is_file():
            return q
    return None


def play(path: str) -> bool:
    """鳴らせたら True。ファイル未設定・プレイヤーなしのときは何もしない。"""
    if not path:
        return False
    p = resolve(path)
    if p is None:
        return False
    for exe, extra in _PLAYERS:
        found = shutil.which(exe)
        if found:
            try:
                subprocess.Popen(
                    [found, *extra, str(p)],
                    stdin=subprocess.DEVNULL,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    start_new_session=True,
                )
                return True
            except OSError:
                continue
    return False
