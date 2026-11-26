#!/usr/bin/env python3
#
# fppdiff.py -- compare two generated files (or directories of them) the way the compiler sees them:
# as sequences of tokens, without comments and whitespace.  With option -l, also compare the source
# position (#line) of every token.
#
# Usage: fppdiff.py [-l] [-q] A B
#
# A and B are files or directories; for directories, all files in A are compared with the files of
# the same name in B.  Exit status 0 if all files are equivalent, 1 otherwise.  Files that only
# differ in the order of their chunks (the text between #line directives) are reported as
# "reordered".
#

import difflib
import getopt
import os
import re
import sys
from collections.abc import Iterator
from typing import TypeAlias

sys.path.insert(0, os.path.join(os.path.dirname(os.path.realpath(__file__)), '..', 'src'))

from fpp.source import Source  # noqa: E402

_LINE = re.compile(r'#\s*(?:line\s+)?(\d+)(?:\s+"([^"]*)")?')

# The tokens of C++: comments, literals (including raw strings), identifiers, punctuators
_TOKEN = re.compile(r'''
    (?P<nl>\n)
  | (?P<ws>(?:[ \t\r\f\v]|\\\n)+)
  | (?P<comment>//[^\n]*|/\*.*?\*/)
  | (?P<string>(?:u8|[uUL])?R"(?P<delim>[^\s()\\]{0,16})\(.*?\)(?P=delim)"
              |(?:u8|[uUL])?"(?:[^"\\\n]|\\.)*")
  | (?P<char>(?:u8|[uUL])?'(?:[^'\\\n]|\\.)+')
  | (?P<number>\.?[0-9](?:[eEpP][-+]|['\w.])*)
  | (?P<ident>[A-Za-z_]\w*)
  | (?P<punct>::|.)
''', re.X | re.S)

# The rest of a preprocessor directive after the '#': everything up to the next newline that is not
# escaped and not inside a comment or literal.
_DIRECTIVE = re.compile(r'''
  (?: [^\n\\/"']+ | \\. | //[^\n]* | /\*.*?\*/
    | "(?:[^"\\\n]|\\.)*" | '(?:[^'\\\n]|\\.)*' | [/"'] )*
''', re.X | re.S)

# Literals and comments in a directive, see directive()
_STRING_OR_COMMENT = re.compile(r'''
  "(?:[^"\\\n]|\\.)*" | '(?:[^'\\\n]|\\.)*' | //[^\n]* | /\*.*?\*/
''', re.X | re.S)

# Tokens that are only layout: they separate other tokens but mean nothing.
LAYOUT = frozenset(('nl', 'ws', 'comment'))

# A token: its text, its position 'file:line' and its chunk number
Tok: TypeAlias = tuple[str, str, int]


def lex(text: str) -> Iterator[tuple[str, int, int]]:
  """The tokens of text as (kind, start, end) triples; a directive is one token."""
  pos = 0
  at_line_start = True
  while pos < len(text):
    if at_line_start and text[pos] == '#':
      d = _DIRECTIVE.match(text, pos + 1)
      assert d is not None      # It matches the empty string, too
      yield 'directive', pos, d.end()
      at_line_start = False
      pos = d.end()
      continue
    m = _TOKEN.match(text, pos)
    assert m is not None and m.lastgroup is not None    # Some alternative matches every character
    kind = m.lastgroup
    yield kind, pos, m.end()
    if kind == 'nl':
      at_line_start = True
    elif kind not in ('ws', 'comment'):
      at_line_start = False
    pos = m.end()


def directive(text: str) -> tuple[str, str]:
  """The name and the arguments of a directive, without comments."""
  text = _STRING_OR_COMMENT.sub(lambda m: ' ' if m.group(0)[0] == '/' else m.group(0),
                                text).replace('\\\n', ' ')
  m = re.match(r'#\s*(\w*)(.*)', text, re.S)
  assert m is not None          # A directive starts with '#'
  return m.group(1), m.group(2).strip()


def tokens(path: str) -> list[Tok]:
  """
  The tokens of a file as (text, 'file:line', chunk) triples; chunk counts the #line directives.
  """
  src = Source(path)
  out = []
  # (physical line, line, file) of the last #line
  base: tuple[int, int, str | None] | None = None
  chunk = 0
  for kind, start, end in lex(src.text):
    if kind in LAYOUT:
      continue
    phys = src.line(start)
    if kind == 'directive':
      name, args = directive(src.text[start:end])
      m = _LINE.fullmatch('#' + name + ' ' + args)
      if m and (name == 'line' or name.isdigit()):
        base = (phys, int(m.group(1)), m.group(2) or (base and base[2]))
        chunk += 1
        continue
      text = '#' + name + ' ' + re.sub(r'\s+', ' ', args)
    else:
      text = src.text[start:end]
    if base:
      pos = f'{base[2]}:{base[1] + phys - base[0] - 1}'
    else:
      pos = f'{os.path.basename(path)}:{phys}'
    out.append((text, pos, chunk))
  return out


def chunks(toks: list[Tok]) -> list[list[str]]:
  """The token texts of each chunk, sorted."""
  out: dict[int, list[str]] = {}
  for text, _, chunk in toks:
    out.setdefault(chunk, []).append(text)
  return sorted(out.values())


def compare(a: str, b: str, lines: bool, quiet: bool) -> bool:
  ta, tb = tokens(a), tokens(b)
  ka = [t for t, _, _ in ta]
  kb = [t for t, _, _ in tb]
  if ka != kb:
    if chunks(ta) == chunks(tb):
      print(f"{a} {b}: reordered")
      return False
    if not quiet:
      print(f"{a} {b}: tokens differ")
      for line in list(difflib.unified_diff(ka, kb, a, b, n=3, lineterm=''))[:40]:
        print('  ' + line)
    return False
  if lines:
    diff = [(x, y) for x, y in zip(ta, tb) if x[:2] != y[:2]]
    if diff:
      if not quiet:
        print(f"{a} {b}: {len(diff)} tokens with different positions")
        for (t, pa, _), (_, pb, _) in diff[:10]:
          print(f"  {t:<20} {pa} / {pb}")
      return False
  return True


def main(argv: list[str]) -> int:
  options, args = getopt.getopt(argv, 'lq')
  opts = dict(options)
  if len(args) != 2:
    sys.exit("usage: fppdiff.py [-l] [-q] A B")
  a, b = args
  if os.path.isdir(a):
    pairs = [(os.path.join(a, n), os.path.join(b, n)) for n in sorted(os.listdir(a))]
  else:
    pairs = [(a, b)]
  ok = True
  for x, y in pairs:
    if not os.path.exists(y):
      print(f"{y}: missing")
      ok = False
    elif not compare(x, y, '-l' in opts, '-q' in opts):
      ok = False
  return 0 if ok else 1


sys.exit(main(sys.argv[1:]))
