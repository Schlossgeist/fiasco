"""
pyprocess: a preprocessor for Fiasco's unit-style C++ modules (FPP dialect).

Messages go to the logger `log`, whose handler `messages` prints them and counts the warnings.
Errors are exceptions (Error).
"""

import logging
import sys
from typing import NamedTuple


class MessageHandler(logging.Handler):
  """
  Prints the messages to the current sys.stderr, which batch mode redirects (logging.StreamHandler
  would keep the stream it was created with), and counts the warnings.
  """
  def __init__(self) -> None:
    super().__init__()
    self.setFormatter(logging.Formatter('%(levelname)s: %(message)s'))
    self.warnings = 0

  def emit(self, record: logging.LogRecord) -> None:
    if record.levelno == logging.WARNING:
      self.warnings += 1
    print(self.format(record), file=sys.stderr)


log = logging.getLogger(__name__)
messages = MessageHandler()
log.addHandler(messages)
log.propagate = False


class Pos(NamedTuple):
  """A position in an input file, for messages."""
  file: str
  line: int

  def __str__(self) -> str:
    return f"{self.file}:{self.line}"


class Error(Exception):
  """
  An error that stops the processing of a module. Logged by the main program. Output files are
  written only after all input has been processed, so an error never leaves partial output behind.
  """
  def __init__(self, pos: Pos | None, msg: str) -> None:
    super().__init__(f"{pos}: {msg}" if pos else msg)
