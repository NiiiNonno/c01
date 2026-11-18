"""キー操作の状態管理。ibus には依存せず、単体でテストできる。

ibus 側（ibus_engine.py）は、キーを Key に直して handle() を呼び、
返ってきた Result と、preedit / candidates / cursor の状態を画面に反映するだけにする。
"""

from __future__ import annotations

from dataclasses import dataclass

from .config import Config
from .configset import ConfigSet
from .core import Interpreter
from .tables import Compiled

NAMED_KEYS = {
    "space", "BackSpace", "Return", "Escape", "Tab",
    "Up", "Down", "Left", "Right", "Page_Up", "Page_Down", "Home", "End", "Delete",
    "Muhenkan", "Henkan",
}


@dataclass
class Key:
    """name: 名前つきキー（NAMED_KEYS のどれか）。char: 印字できる1文字（space は ' '）。"""

    name: str = ""
    char: str = ""
    ctrl: bool = False
    alt: bool = False
    shift: bool = False
    super: bool = False


@dataclass
class Result:
    handled: bool = False
    commit: str = ""
    error: bool = False


def parse_key_spec(spec: str) -> tuple[bool, bool, bool, bool, str]:
    """'ctrl+shift+m' → (ctrl, alt, shift, super, 'm')"""
    parts = [p.strip() for p in spec.split("+") if p.strip()]
    if not parts:
        raise ValueError(f"キーの指定が空です: {spec!r}")
    mods = {"ctrl": False, "alt": False, "shift": False, "super": False}
    for p in parts[:-1]:
        p = p.lower()
        if p not in mods:
            raise ValueError(f"修飾キーは ctrl/alt/shift/super: {spec!r}")
        mods[p] = True
    last = parts[-1]
    return mods["ctrl"], mods["alt"], mods["shift"], mods["super"], last


class Session:
    """configset があれば、モードキーで、その中の設定（config）を順に切り替える。

    compiled・config は、いまの（index 番目の）設定のもの。
    """

    def __init__(self, compiled: Compiled, config: Config, configset: ConfigSet | None = None, index: int = 0):
        self.configset = configset
        self.index = index
        self.buf = ""
        self.cands: list[str] = []
        self.cursor = 0
        # 無変換キーで pure（片仮名など）を選んでいるときの、表の番号（設定の pure の順、0 から。選んでいなければ None）と文字列
        self.pure_idx: int | None = None
        self.pure_str = ""
        self._use(config, compiled)

    def _use(self, config: Config, compiled: Compiled) -> None:
        self.c = compiled
        self.cfg = config
        self.interp = Interpreter(compiled, config.max_split_kanji)
        self.page_size = config.page_size
        self._mode_keys = [parse_key_spec(s) for s in config.mode_keys]
        self._pure_keys = [parse_key_spec(s) for s in config.pure_keys]

    @property
    def direct(self) -> bool:
        return self.cfg.direct

    @property
    def name(self) -> str:
        """いまの設定の名前（画面に出す）。"""
        return self.cfg.name or self.cfg.id

    # --- 画面に出す状態 ------------------------------------------------
    @property
    def pure_text(self) -> str | None:
        """無変換キーで選んでいる pure の文字列。選んでいなければ None。"""
        return None if self.pure_idx is None else self.pure_str

    @property
    def preedit(self) -> str:
        if self.pure_idx is not None:
            return self.pure_str
        if self.cfg.preedit == "map":
            m = self.c.preedit_map
            return "".join(m.get(ch, ch) for ch in self.buf)
        return self.buf

    @property
    def page_start(self) -> int:
        return (self.cursor // self.page_size) * self.page_size

    def reset(self) -> None:
        self.buf = ""
        self.cands = []
        self.cursor = 0
        self._leave_pure()

    # --- 内部 ----------------------------------------------------------
    def _recompute(self) -> None:
        self.cands = self.interp.candidates(self.buf)
        self.cursor = 0

    def _leave_pure(self) -> None:
        self.pure_idx = None
        self.pure_str = ""

    def _pure_key(self) -> Result:
        """無変換キー: pure で確定する文字列を選ぶ。押すたびに次の表に替わる。確定は、次のキー（またはスペース・Enter）で。"""
        choices = self.interp.pure_choices(self.buf, self.cfg.pure_force)
        if not choices:
            return self._error()
        nxt = choices[0]
        if self.pure_idx is not None:
            # いまの表より番号が大きい最初のもの。なければ最初に戻る（数字で選んだ表が並びに無くても動く）
            nxt = next((c for c in choices if c[0] > self.pure_idx), choices[0])
        self.pure_idx, self.pure_str = nxt
        return Result(handled=True)

    def _pure_number(self, n: int) -> Result:
        """無変換のあとの数字キー: pure の n 番目（設定の順、0 から）の表で読む。"""
        text = self.interp.pure_text(self.buf, n)
        if text is None:
            return self._error()
        self.pure_idx, self.pure_str = n, text
        return Result(handled=True)

    def _commit_pure(self) -> str:
        text = self.pure_text or ""
        self.reset()
        return text

    def _is_mode_key(self, key: Key) -> bool:
        return self._matches(key, self._mode_keys)

    def _matches(self, key: Key, specs) -> bool:
        for ctrl, alt, shift, sup, last in specs:
            if (ctrl, alt, shift, sup) != (key.ctrl, key.alt, key.shift, key.super):
                continue
            if key.name and key.name.lower() == last.lower():
                return True
            if key.char and key.char.lower() == last.lower():
                return True
        return False

    def cycle_config(self) -> bool:
        """次の設定へ。切り替えられなければ（表が読めないなど）、いまのままで False。"""
        return self.switch_config(self.index + 1)

    def switch_config(self, index: int) -> bool:
        cs = self.configset
        if cs is None or len(cs) <= 1:
            self.reset()
            return True
        index %= len(cs)
        try:
            cfg, compiled = cs.config(index), cs.compiled(index)
        except Exception:  # noqa: BLE001 - 切り替えに失敗しても、いまの設定で入力を続ける
            self.reset()
            return False
        self.index = index
        self._use(cfg, compiled)
        self.reset()
        return True

    def _commit_index(self, idx: int, suffix: str = "") -> Result:
        text = self.cands[idx] + suffix
        self.reset()
        return Result(handled=True, commit=text)

    def _error(self) -> Result:
        return Result(handled=True, error=True)

    def select_index(self, idx: int) -> Result:
        """候補の番号を直接指定して確定する（マウスで候補を押したとき用）。"""
        if 0 <= idx < len(self.cands):
            return self._commit_index(idx)
        return self._error()

    # --- キー入力 ------------------------------------------------------
    def handle(self, key: Key) -> Result:
        if self._is_mode_key(key):
            return Result(handled=True, error=not self.cycle_config())

        if self.direct:
            return Result(handled=False)

        # Ctrl / Alt / Super つきのキーは、アプリのショートカットなのでそのまま渡す
        if key.ctrl or key.alt or key.super:
            return Result(handled=False)

        if self.buf and self._matches(key, self._pure_keys):
            return self._pure_key()

        if self.pure_idx is not None:
            return self._handle_pure(key)

        if not self.buf:
            return self._handle_empty(key)
        return self._handle_composing(key)

    def _handle_empty(self, key: Key) -> Result:
        ch = key.char
        if not ch or key.name in NAMED_KEYS and key.name != "space":
            return Result(handled=False)
        if ch == " ":
            return Result(handled=False)  # ふつうの空白はアプリに任せる
        if ch in self.c.buffer_chars and ch != "'":  # ' は首辞のあとにだけ打てる
            self.buf = ch
            self._recompute()
            return Result(handled=True)
        if ch in self.c.symbols:
            return Result(handled=True, commit=self.c.symbols[ch])
        return Result(handled=False)

    def _handle_pure(self, key: Key) -> Result:
        """pure を選んでいる間のキー。スペース・Enter は確定だけ。Esc は選択をやめる。
        BackSpace は選択をやめて、1字消す。数字キー（表が数字を打鍵に使わないとき）は、pure の表の番号で選ぶ。
        それ以外のキーは、選んだ pure を確定してから、そのキーを新しく打つ。"""
        name = key.name
        ch = key.char
        if len(ch) == 1 and ch.isdigit() and ch.isascii() and ch not in self.c.buffer_chars:
            return self._pure_number(int(ch))
        if name == "space" or key.char == " " or name == "Return":
            return Result(handled=True, commit=self._commit_pure())
        if name == "Escape":
            self._leave_pure()
            return Result(handled=True)
        if name == "BackSpace":
            self._leave_pure()
            return self._handle_composing(key)
        text = self._commit_pure()
        r = self.handle(key)
        return Result(handled=r.handled, commit=text + r.commit, error=r.error)

    def _handle_composing(self, key: Key) -> Result:
        n = len(self.cands)
        name, ch = key.name, key.char

        if name == "space" or ch == " ":
            if n:
                return self._commit_index(self.cursor)
            return self._error()

        if ch.isdigit() and len(ch) == 1 and ch.isascii() and ch not in self.c.buffer_chars:  # 表が数字を打鍵に使うなら、選択には使わない
            idx = self.page_start + int(ch)
            if idx < n:
                return self._commit_index(idx)
            return self._error()

        if name == "Down":
            if n:
                self.cursor = (self.cursor + 1) % n
            return Result(handled=True)
        if name == "Up":
            if n:
                self.cursor = (self.cursor - 1) % n
            return Result(handled=True)
        if name == "Page_Down":
            if n:
                nxt = self.page_start + self.page_size
                self.cursor = nxt if nxt < n else 0
            return Result(handled=True)
        if name == "Page_Up":
            if n:
                if self.page_start - self.page_size >= 0:
                    self.cursor = self.page_start - self.page_size
                else:
                    self.cursor = ((n - 1) // self.page_size) * self.page_size
            return Result(handled=True)

        if name == "Return":
            text = self.buf  # 打った文字のまま確定（英単語などを書くとき用）
            self.reset()
            return Result(handled=True, commit=text)
        if name == "Escape":
            self.reset()
            return Result(handled=True)
        if name == "BackSpace":
            self.buf = self.buf[:-1]
            self._recompute()
            return Result(handled=True)
        if name in ("Left", "Right", "Home", "End", "Tab", "Delete"):
            return Result(handled=True)  # いまは何もしない（キーを食べるだけ）

        if ch and ch in self.c.buffer_chars:
            self.buf += ch
            self._recompute()
            return Result(handled=True)

        # 記号キー・大文字など: いまのまとまりを確定してから、その文字を入れる
        if ch and ch.isprintable():
            if not n:
                return self._error()
            suffix = self.c.symbols.get(ch, ch)
            return self._commit_index(self.cursor, suffix)

        return Result(handled=False)
