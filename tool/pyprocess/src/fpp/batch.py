"""
Batch mode: process many modules in one run (option --batch).

Each line of the batch file holds the options and input files of one module.  This saves the startup
of the interpreter and of tree-sitter for every module.  With -j, a multiprocessing pool processes
the modules in parallel, in worker processes forked after the imports.  The messages of each module
are collected and printed in the order of the batch file.
"""

import contextlib
import functools
import io
import os
import shlex
import sys
from argparse import ArgumentParser, ArgumentTypeError, Namespace
from collections.abc import Callable

from . import Error, Pos, log


def add_arguments(parser: ArgumentParser) -> None:
  g = parser.add_argument_group("batch mode",
    "Process several modules in one run. Each line of the batch file holds the options and input "
    "files of one module, quoted like in a shell; the other options of the command line apply to "
    "all modules (a line can override them). '#' starts a comment. An error in one module does "
    "not stop the others.")
  g.add_argument('--batch', help="read the modules from FILE (no input files on the command line)",
                 type=existing_file, metavar='FILE')
  g.add_argument('-j', '--jobs', help="spawn N parallel processes (without N, one per CPU)",
                 type=int, nargs='?', const=0, default=1, metavar='N')


def existing_file(path: str) -> str:
  """For argparse: `path` must name an existing file."""
  if not os.path.isfile(path):
    raise ArgumentTypeError(f"no such file: '{path}'")
  return path


def run(opts: Namespace, parse: Callable[[list[str]], Namespace],
        process: Callable[[Namespace], int]) -> int:
  """
  Process the modules of the batch file opts.batch: parse() turns a line into the options of a
  module, process() processes a module and returns its exit status.  Returns the highest status.
  """
  try:
    modules = _read(opts.batch, parse)
  except Error as e:
    log.error(e)
    return 2
  work = functools.partial(_captured, process)
  jobs = min(opts.jobs or os.cpu_count() or 1, len(modules))
  if jobs > 1:
    import multiprocessing      # Here, because it takes longer than the rest of the startup
    # Forked workers inherit the imported modules and the tree-sitter parser.
    with multiprocessing.get_context('fork').Pool(jobs) as pool:
      results = pool.map(work, modules)
  else:
    results = [work(m) for m in modules]
  sys.stderr.write(''.join(messages for _, messages in results))
  return max((status for status, _ in results), default=0)


def _read(path: str, parse: Callable[[list[str]], Namespace]) -> list[Namespace]:
  """The options of the modules in the batch file `path`."""
  try:
    with open(path, encoding='utf-8') as f:
      lines = f.readlines()
  except OSError as e:
    raise Error(None, f"cannot open {path} for reading: {e.strerror}")
  modules = []
  for num, line in enumerate(lines, 1):
    try:
      if argv := shlex.split(line, comments=True):
        modules.append(parse(argv))
    except (SystemExit, ValueError) as e:
      # argparse has printed its message; shlex has not.
      raise Error(Pos(path, num), "invalid line" + (f": {e}" if isinstance(e, ValueError) else ""))
  return modules


def _captured(process: Callable[[Namespace], int], opts: Namespace) -> tuple[int, str]:
  """process(opts), with the messages to stderr returned instead of printed."""
  with contextlib.redirect_stderr(io.StringIO()) as messages:
    status = process(opts)
  return status, messages.getvalue()
