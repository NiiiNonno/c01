"""コマンドライン。設定の確認、表のコンパイル、変換の試し打ち、ibus への登録。

  c01 compile            表をコンパイルする（設定やCSVを変えたら実行）
  c01 try [打鍵列...]     変換の候補を確かめる（引数なしなら対話）
  c01 list               選べる表の一覧
  c01 kana [FILE...]     テキストの平仮名を片仮名に変える（-r で逆）
  c01 import-cangjie F   Cangjie5*.txt を C01 の CSV に変換する
  c01 import-table F     rime の dict.yaml / fcitx5 の table（五筆・嘸蝦米・大易など）を CSV に変換する
  c01 install-ibus       ibus に C01 を登録する
"""

from __future__ import annotations

import argparse
import os
import stat
import sys
import time
from pathlib import Path

from .config import (
    ConfigError,
    default_config_path,
    list_choices,
    list_config_ids,
    load_config,
    user_data_dir,
)
from .configset import ConfigSet
from .core import Interpreter
from .kana import hira_to_kata, kata_to_hira
from .tables import TableError, compile_tables, load_or_compile, save_compiled


def _load(args) -> tuple:
    """-c で選んだ設定（なければ configs の先頭）。-t で尾辞の表を差し替えられる。"""
    cfg = load_config(args.config, getattr(args, "use", None))
    if getattr(args, "tail", None):
        cfg.tail = [s for s in args.tail.split(",") if s]
    cfg.validate()
    return cfg


def _compile_one(cfg) -> None:
    t = time.perf_counter()
    c = compile_tables(cfg)
    save_compiled(c, cfg.id)
    dt = time.perf_counter() - t
    label = f"{cfg.id}（{cfg.name}）" if cfg.name != cfg.id else cfg.id
    if cfg.direct:
        print(f"{label}: 直接入力なので、表は使いません")
        return
    print(f"{label}: コンパイルしました（{dt:.2f}秒）")
    n_head = sum(len(v) for v in c.heads.values())
    n_comp = sum(len(v) for v in c.compound.values())
    print(f"  tail {', '.join(str(len(t)) for t in c.tails) or '-'} 件 / pure {', '.join(str(len(t)) for t in c.pures) or '-'} 件 / 記号 {len(c.symbols)} 件")
    print(f"  首辞の字 {n_head} 字（{len(c.heads)} コード）/ 複合首辞 {n_comp} 件（{len(c.compound)} 打鍵列）")
    for w in c.warnings:
        print(f"  注意: {w}")


def cmd_compile(args) -> int:
    """configs に並べた設定を、全部コンパイルする（-c で1つだけにもできる）。"""
    if getattr(args, "use", None):
        _compile_one(_load(args))
        return 0
    for cfg in ConfigSet(args.config).configs:
        _compile_one(cfg)
    return 0


def _show(interp: Interpreter, token: str, limit: int, force: bool = True) -> None:
    cands = interp.candidates(token)
    if not cands:
        print(f"{token}\t(解釈できません: スペースでエラー音)")
    else:
        shown = "  ".join(f"{i}:{t}" for i, t in enumerate(cands[:limit]))
        more = f"  …他{len(cands) - limit}件" if len(cands) > limit else ""
        print(f"{token}\t{shown}{more}")
    pures = interp.pure_choices(token, force)
    if pures:
        print(f"\t無変換キー: {'  '.join(f'{i}:{t}' for i, t in pures)}")


def cmd_try(args) -> int:
    cfg = _load(args)
    c = load_or_compile(cfg)
    interp = Interpreter(c, cfg.max_split_kanji)
    if cfg.direct:
        print("直接入力の設定には、変換がありません", file=sys.stderr)
        return 2
    if args.keys:
        for tok in " ".join(args.keys).split():
            _show(interp, tok, args.limit, cfg.pure_force)
        return 0
    print(f"設定: {cfg.id}（{cfg.name}）。スペースで区切って打鍵列を入れる。空行で終了")
    while True:
        try:
            line = input("> ")
        except EOFError:
            break
        if not line.strip():
            break
        for tok in line.split():
            _show(interp, tok, args.limit, cfg.pure_force)
    return 0


def cmd_list(args) -> int:
    for sub in ("head", "tail", "pure", "compound", "symbols", "preedit", "variants"):
        names = list_choices(sub)
        print(f"{sub}: {', '.join(names) if names else '(なし)'}")
    print(f"利用者の表を置く場所: {user_data_dir()}")
    print(f"設定ファイル: {default_config_path()}")
    try:
        cs = ConfigSet(None)
        print("設定（モードキーで切り替える順）:")
        for cfg in cs.configs:
            print(f"  {cfg.id}\t{cfg.name}\t{cfg.description}")
    except ConfigError as e:
        print(f"設定: {e}")
    others = [i for i in list_config_ids()]
    print(f"選べる設定: {', '.join(others) if others else '(なし)'}")
    return 0


def cmd_kana(args) -> int:
    conv = kata_to_hira if args.reverse else hira_to_kata
    if not args.files:
        if args.in_place:
            print("-i はファイルを指定したときだけ使えます", file=sys.stderr)
            return 2
        sys.stdout.write(conv(sys.stdin.read()))
        return 0
    for name in args.files:
        path = Path(name)
        text = conv(path.read_text(encoding="utf-8"))
        if args.in_place:
            path.write_text(text, encoding="utf-8")
        elif args.output:
            Path(args.output).write_text(text, encoding="utf-8")
        else:
            sys.stdout.write(text)
    return 0


def cmd_import_cangjie(args) -> int:
    from .importer import import_cangjie5_txt

    dst = Path(args.out) if args.out else user_data_dir() / "head" / f"{args.name}.csv"
    kept, skipped = import_cangjie5_txt(Path(args.src), dst)
    print(f"{dst} に {kept} 行を書きました（{skipped} 行は飛ばしました）")
    return 0


def cmd_import_table(args) -> int:
    from .importer import import_fcitx_table, import_rime_dict

    src = Path(args.src)
    fmt = args.format
    if fmt == "auto":
        fmt = "rime" if src.name.endswith(".yaml") else "fcitx"
    dst = Path(args.out) if args.out else user_data_dir() / "head" / f"{args.name or src.name.split('.')[0]}.csv"
    fn = import_rime_dict if fmt == "rime" else import_fcitx_table
    kept, skipped = fn(src, dst)
    print(f"{dst} に {kept} 行を書きました（{skipped} 行は飛ばしました）")
    return 0


COMPONENT_XML = """<?xml version="1.0" encoding="utf-8"?>
<component>
  <name>org.freedesktop.IBus.C01</name>
  <description>C01: ローマ字の仮名と倉頡で漢字を統一入力</description>
  <exec>{exec_path} --ibus</exec>
  <version>{version}</version>
  <author>C01</author>
  <license>MIT</license>
  <textdomain>c01</textdomain>
  <engines>
    <engine>
      <name>c01</name>
      <language>ja</language>
      <license>MIT</license>
      <author>C01</author>
      <icon>input-keyboard</icon>
      <layout>default</layout>
      <longname>C01</longname>
      <description>ローマ字の仮名と倉頡で漢字を統一入力</description>
      <rank>1</rank>
    </engine>
  </engines>
</component>
"""


def cmd_install_ibus(args) -> int:
    from . import __version__

    root = Path(__file__).resolve().parent.parent
    launcher = root / "ibus" / "c01-engine"
    if not launcher.exists():
        print(f"起動スクリプトが見つかりません: {launcher}", file=sys.stderr)
        return 1
    launcher.chmod(launcher.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)

    if not args.user:
        # ibus-daemon が確実に読むのは /usr/share/ibus/component（と IBUS_COMPONENT_PATH）だけ
        comp_dir = Path("/usr/share/ibus/component")
    else:
        base = os.environ.get("XDG_DATA_HOME") or str(Path.home() / ".local" / "share")
        comp_dir = Path(base) / "ibus" / "component"
    xml = COMPONENT_XML.format(exec_path=str(launcher), version=__version__)
    dst = comp_dir / "c01.xml"
    if args.print_only:
        print(f"# 書き込み先: {dst}")
        print(xml)
        return 0
    try:
        comp_dir.mkdir(parents=True, exist_ok=True)
        dst.write_text(xml, encoding="utf-8")
    except PermissionError:
        print(f"{dst} に書けません。sudo で実行してください（sudo python3 -m c01 install-ibus）", file=sys.stderr)
        return 1
    print(f"{dst} を書きました")
    print("次を実行すると反映されます:")
    print("  c01 compile            # 表のコンパイル（まだなら）")
    print("  ibus write-cache       # 登録の一覧を作り直す")
    print("  ibus restart           # ibus を再起動")
    print("  ibus list-engine | grep c01   # 出れば登録できている")
    print("そのあと 設定 → キーボード → 入力ソース → ＋ → 日本語 の中の C01 を追加してください")
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="c01", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--config", help=f"設定ファイル（既定: {default_config_path()}）")
    sub = p.add_subparsers(dest="cmd", required=True)

    s = sub.add_parser("compile", help="表をコンパイルする（configs の設定を全部。-c で1つだけ）")
    s.add_argument("-c", "--use", metavar="設定", help="設定の名前（例: blue）")
    s.set_defaults(func=cmd_compile)

    s = sub.add_parser("try", help="変換の候補を確かめる")
    s.add_argument("keys", nargs="*", help="打鍵列（スペース区切りで複数）")
    s.add_argument("-c", "--use", metavar="設定", help="設定の名前（例: blue。既定は configs の先頭）")
    s.add_argument("-t", "--tail", help="尾辞の表の名前（例: katakana-hepburn。コンマで区切って複数。既定は設定のもの）")
    s.add_argument("-n", "--limit", type=int, default=12, help="表示する候補の最大数")
    s.set_defaults(func=cmd_try)

    s = sub.add_parser("list", help="選べる表の一覧")
    s.set_defaults(func=cmd_list)

    s = sub.add_parser("kana", help="テキストの平仮名を片仮名に変える（標準入力→標準出力）")
    s.add_argument("files", nargs="*", help="ファイル（省略すると標準入力）")
    s.add_argument("-r", "--reverse", action="store_true", help="片仮名を平仮名に変える")
    s.add_argument("-i", "--in-place", action="store_true", help="ファイルを書き換える")
    s.add_argument("-o", "--output", help="出力先のファイル（ファイルが1つのとき）")
    s.set_defaults(func=cmd_kana)

    s = sub.add_parser("import-cangjie", help="Cangjie5*.txt をCSVに変換する")
    s.add_argument("src", help="Cangjie5.txt のパス")
    s.add_argument("--name", default="cangjie5", help="利用者の表の名前（既定: cangjie5）。data/head/<名前>.csv に出る")
    s.add_argument("--out", help="出力先を直接指定する")
    s.set_defaults(func=cmd_import_cangjie)

    s = sub.add_parser("import-table", help="rime の dict.yaml / fcitx5 の table を CSV に変換する")
    s.add_argument("src", help="wubi86.dict.yaml や boshiamy.txt などのパス")
    s.add_argument("--format", choices=["auto", "rime", "fcitx"], default="auto", help="形式（既定: 拡張子で判断）")
    s.add_argument("--name", help="利用者の表の名前（既定: ファイル名の最初の部分）。data/head/<名前>.csv に出る")
    s.add_argument("--out", help="出力先を直接指定する")
    s.set_defaults(func=cmd_import_table)

    s = sub.add_parser("install-ibus", help="ibus に登録する")
    s.add_argument("--user", action="store_true", help="~/.local/share/ibus/component に入れる（ibus が読まない場合が多い）")
    s.add_argument("--print-only", action="store_true", help="書かずに内容だけ表示する")
    s.set_defaults(func=cmd_install_ibus)
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        return args.func(args)
    except (ConfigError, TableError, FileNotFoundError) as e:
        print(f"エラー: {e}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
