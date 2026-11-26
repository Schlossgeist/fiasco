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

from fpp import Error, log, messages
from fpp.module import Module
from fpp.reader import Reader
from fpp.source import Source
from fpp.writer import Generator


def parse_args(parser: argparse.ArgumentParser, argv: Sequence[str]) -> argparse.Namespace:
  args = parser.parse_args(argv)
  args.header_lines = args.header_lines and args.lines  # -l implies -L
  return args


def outputs(module: Module, opts: argparse.Namespace) -> list[tuple[str, str]]:
  """The output files as (name, text) pairs."""
  public_base = opts.header or opts.base
  if not opts.out_base:
    out_base = opts.prefix + opts.base
    header_base = opts.prefix + public_base
  else:
    out_base = header_base = opts.out_base
  public_header = f'{public_base}.{opts.header_ext}'
  private_header = f'{opts.base}_i.{opts.header_ext}'

  gen = Generator(module, opts)
  files = [(f'{header_base}.{opts.header_ext}', gen.public_header()),
           (f'{out_base}_i.{opts.header_ext}', gen.private_header(public_header))]
  for part in module.impl_parts:
    text, empty = gen.implementation(part, [public_header, private_header])
    suffix = '-' + part if part else ''
    name = f'{out_base}{suffix}.{opts.source_ext}'
    files.append((name, '' if empty and opts.truncate else text))
  return files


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
      log.error("cannot write %s: %s", name, e.strerror)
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
  try:
    reader = Reader(opts)
    for path in opts.files:
      reader.read(Source(path))
    files = outputs(reader.module, opts)
  except Error as e:
    log.error(e)
    return 128

  # With -W, warnings are errors: like after other errors, no output.
  if messages.warnings:
    log.warning("found %d warning(s)", messages.warnings)
    if opts.werror:
      return 128
  if not write(files, opts.update):
    return 128
  return 0


if __name__ == '__main__':
  sys.exit(main(sys.argv[1:]))
