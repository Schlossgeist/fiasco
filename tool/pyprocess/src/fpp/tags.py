import re
from dataclasses import dataclass, field
from typing import Iterator, NoReturn

from . import Error, Pos

_TOKEN = re.compile(r'&&|\|\||[-,|&!(){}]|[^-,|&!(){}\s]+')
_OPERATORS = frozenset({'&&', '||', '-', ',', '|', '&', '!', '(', ')', '{', '}'})
# Binary operators by increasing precedence; odd levels are conjunctions.
_BINARY = (frozenset({',', '||'}), frozenset({'-', '&&'}), frozenset({'|'}), frozenset({'&'}))
_CLOSE = {'(': ')', '{': '}'}


@dataclass(slots=True)
class _Parser:
  expr: str
  enabled: set[str]
  pos: Pos | None = None
  tokens: Iterator[str] = field(init=False)
  cur: str | None = field(init=False)

  def __post_init__(self) -> None:
    self.tokens = iter(_TOKEN.findall(self.expr))
    self.cur = next(self.tokens, None)

  def fail(self) -> NoReturn:
    raise Error(self.pos, f"syntax error in tag '{self.expr}'")

  def take(self) -> str | None:
    tok = self.cur
    self.cur = next(self.tokens, None)
    return tok

  def binary(self, level: int = 0) -> bool:
    if level == len(_BINARY):
      return self.unary()
    value = self.binary(level + 1)
    while self.cur in _BINARY[level]:
      self.take()
      rhs = self.binary(level + 1)
      value = (value and rhs) if level % 2 else (value or rhs)
    return value

  def unary(self) -> bool:
    tok = self.take()
    if tok == '!':
      return not self.unary()
    if tok in _CLOSE:
      value = self.binary()
      if self.take() != _CLOSE[tok]:
        self.fail()
      return value
    if tok is None or tok in _OPERATORS:
      self.fail()
    return tok in self.enabled


def evaluate(expr: str, enabled: set[str], pos: Pos | None = None) -> bool:
  """Evaluate the tag expression `expr`. `enabled` is the set of true tags."""
  p = _Parser(expr, enabled, pos)
  value = p.binary()
  if p.cur is not None:
    p.fail()
  return value
