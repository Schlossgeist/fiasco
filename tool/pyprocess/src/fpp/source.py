import re
from bisect import bisect_right
from collections.abc import Iterable
from typing import NamedTuple

from . import Error, Pos

# Blanks and comments
_LAYOUT = re.compile(r'(?:\s|\\\n|//[^\n]*|/\*.*?\*/)*', re.S)
_STRING_OR_COMMENT = re.compile(r'''
  "(?:[^"\\\n]|\\.)*" | '(?:[^'\\\n]|\\.)*' | //[^\n]* | /\*.*?\*/
''', re.X | re.S)


class SourceSpan(NamedTuple):
  """The range [`start`, `end`) of characters in a source file."""
  start: int
  end: int


class Source:
  """
  A single input file.
  Maps character offsets to lines and enables substituting ranges in the text.
  """
  def __init__(self, path: str) -> None:
    try:
      with open(path, encoding='utf-8', errors='surrogateescape') as f:
        text = f.read()
    except OSError as e:
      raise Error(None, f"cannot open {path} for reading: {e.strerror}")
    if text and not text.endswith('\n'):
      text += '\n'
    self.path = path
    self.text = text
    self._line_starts = [0] + [m.end() for m in re.finditer('\n', text)]
    self._subst: dict[int, tuple[int, str]] = {}

  def line(self, offset: int) -> int:
    """Line number (starting at 1) of the character at offset."""
    return bisect_right(self._line_starts, offset)

  def pos(self, offset: int) -> Pos:
    return Pos(self.path, self.line(offset))

  def code_start(self, span: SourceSpan) -> int:
    """Offset of the first code in the `span` (after blanks and comments), or end."""
    m = _LAYOUT.match(self.text, span.start, span.end)
    assert m is not None        # It matches the empty string, too
    return m.end()

  def directive(self, span: SourceSpan) -> tuple[str, str]:
    """The name and the arguments of the directive in `span`, without comments."""
    text = _STRING_OR_COMMENT.sub(lambda m: ' ' if m.group(0)[0] == '/' else m.group(0),
                                  self.text[span.start:span.end]).replace('\\\n', ' ')
    m = re.match(r'#\s*(\w*)(.*)', text, re.S)
    assert m is not None        # A directive starts with '#'
    return m.group(1), m.group(2).strip()

  def substitute(self, span: SourceSpan, text: str) -> None:
    """Register the substitution of `span` with `text` for this source file."""
    self._subst[span.start] = (span.end, text)

  def slice(self, span: SourceSpan) -> str:
    """The span of the source text with substitutions applied."""
    out: list[str] = []
    pos = span.start
    for s in sorted(k for k in self._subst if span.start <= k < span.end):
      e, replacement = self._subst[s]
      if e <= span.end:
        out.extend((self.text[pos:s], replacement))
        pos = e
    return ''.join(out) + self.text[pos:span.end]

  def cut(self, span: SourceSpan, cuts: Iterable[SourceSpan]) -> str:
    """
    The span of the source text without the spans in `cuts`. A cut is replaced by the newlines it
    contains (trailing whitespace is dropped) so the line structure of the text stays the same.
    """
    out: list[str] = []
    pos = span.start
    for s, e in sorted(cuts):
      if pos <= s and e <= span.end:
        out.extend((self.slice(SourceSpan(pos, s)), '\n' * self.text.count('\n', s, e)))
        pos = span.end - len(self.text[e:span.end].lstrip(' \t'))
    return ''.join(out) + self.slice(SourceSpan(pos, span.end))
