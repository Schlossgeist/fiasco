#!/usr/bin/env python3
"""
pyprocess -- a preprocessor for Fiasco's unit-style C++ modules.

Generates public and private headers and implementation files from the modules given on the
command line.
"""

import argparse
import os
import sys
from collections.abc import Iterable, Sequence


def parse_args(parser: argparse.ArgumentParser, argv: Sequence[str]) -> argparse.Namespace:
  args = parser.parse_args(argv)
  args.header_lines = args.header_lines and args.lines  # -l implies -L
  return args


def _unchanged(name: str, text: str) -> bool:
  """True if the file `name` exists and contains `text`."""
  try:
    with open(name, encoding='utf-8', errors='surrogateescape') as f:
      return f.read() == text
  except OSError:
    return False


def write(files: Iterable[tuple[str, str]], update: bool) -> bool:
  """
  Write the output files in (name, text) pairs. With `update` (-u), files whose contents did not
  change are left alone and the others are replaced in one step: written to new_<name> and renamed.
  Returns False on errors.
  """
  for name, text in files:
    if update and _unchanged(name, text):
      continue
    head, tail = os.path.split(name)
    new = os.path.join(head, 'new_' + tail) if update else name
    try:
      with open(new, 'w', encoding='utf-8', errors='surrogateescape') as f:
        f.write(text)
      if new != name:
        os.replace(new, name)
    except OSError as e:
      print(f"error: cannot write {name}: {e.strerror}", file=sys.stderr)
      return False
  return True


def main(argv: Sequence[str]) -> int:
  # -h is the name of the public header, so help is only --help.
  p = argparse.ArgumentParser(prog='pyprocess', add_help=False, description="Generate headers and "
                              "implementation files from unit-style C++ modules.")
  arg = p.add_argument
  arg('--help',  help="show this help message", action='help')
  arg('files',   help="input module", nargs='+', metavar='FILE')
  arg('-c',      help="base name for generated include directives, headers and source files",
                 dest='base', required=True, metavar='BASE_NAME')
  arg('-C',      help="file extension of generated source files (default: %(default)s)",
                 dest='source_ext', default='cc', metavar='EXT')
  arg('-d',      help="report dropped sections", dest='verbose_drop', action='store_true')
  arg('-e',      help="enable sections by giving a space separated list of tags in TAG_LIST",
                 dest='tags', type=lambda tags: set(tags.split()), metavar='TAG_LIST')
  arg('-h',      help="name of the generated public header (overrides -c)", dest='header',
                 metavar='HEAD_NAME')
  arg('-H',      help="file extension of generated headers (default: %(default)s)",
                 dest='header_ext', default='h', metavar='EXT')
  arg('-i',      help="make inline functions real inline", dest='inline', action='store_true')
  arg('-l',      help="do not generate #line directives", dest='lines', action='store_false')
  arg('-L',      help="do not generate #line directives in headers", dest='header_lines',
                 action='store_false')
  arg('-o',      help="base name of the output files (defaults to -c, overrides -p)",
                 dest='out_base', metavar='SOURCE_BASE')
  arg('-p',      help="prefix for the names of output files", dest='prefix', default='',
                 metavar='PREFIX')
  arg('-s',      help="generate one source file per input file (not one per section tag)",
                 dest='per_file', action='store_true')
  arg('-t',      help="truncate empty source files to zero length", dest='truncate',
                 action='store_true')
  arg('-u',      help="write only output files whose contents changed", dest='update',
                 action='store_true')
  arg('-v',      help="turn on verbose mode", dest='verbose', action='store_true')
  arg('-w',      help="warn if NEEDS names a function without inline code", dest='warn_no_inline',
                 action='store_true')
  arg('-W',      help="treat warnings as errors", dest='werror', action='store_true')

  opts = parse_args(p, argv)
  files: list[tuple[str, str]] = []  # The output files: (name, text) pairs
  if not write(files, opts.update):
    return 128
  return 0


if __name__ == '__main__':
  sys.exit(main(sys.argv[1:]))
