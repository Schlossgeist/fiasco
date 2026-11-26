#!/usr/bin/env python3
#
# parity.py -- run the Perl preprocess and pyprocess on all modules of Fiasco build directories,
# with the options of the real build, and compare the results with fppdiff (tokens, and with -l also
# #line positions).
#
# Usage: parity.py [-j jobs] [-l] -o outdir builddir...
#
# The build directories are only read: the make variables of a build (PREPROCESS_PARTS, ...) are
# queried in a copy of its configuration files in outdir.  The outputs go to
# outdir/<build>/{perl,py}.
#

import concurrent.futures
import getopt
import os
import re
import shutil
import subprocess
import sys
from collections.abc import Iterator

HERE = os.path.dirname(os.path.realpath(__file__))
# The commands of the tools
PYPROCESS = [sys.executable, os.path.join(HERE, '..', 'src', 'pyprocess.py')]
PREPROCESS = [os.path.join(HERE, '..', '..', 'preprocess', 'src', 'preprocess')]
FPPDIFF = [sys.executable, os.path.join(HERE, 'fppdiff.py')]

CONFIG_FILES = ('Makefile', 'globalconfig.out', 'globalconfig.h', 'globalconfig.tags',
                'Makeconf.local', '.Host-config', '.Compiler-config', '.Modules.deps')
VARS = ('srcdir', 'PREPROCESS_PARTS', 'PREPROCESS_FLAGS', 'ALWAYS_INLINE', 'VPATH')


def make_vars(build: str, scratch: str) -> dict[str, str]:
  """The make variables VARS of a build, queried in a copy of its config."""
  os.makedirs(scratch, exist_ok=True)
  for f in CONFIG_FILES:
    if os.path.exists(os.path.join(build, f)):
      shutil.copy2(os.path.join(build, f), scratch)
  recipe = '; '.join(f'echo "{v}=$({v})"' for v in VARS)
  out = subprocess.run(['make', '-s', '--no-print-directory', '--eval', 'parity-vars: ; @' + recipe,
                        'parity-vars'], cwd=scratch, capture_output=True, text=True).stdout
  values = {}
  for line in out.splitlines():     # The last value counts
    name, _, value = line.partition('=')
    if name in VARS:
      values[name] = value.strip()
  return values


def modules(build: str) -> Iterator[tuple[str, list[str]]]:
  """(module, [source names]) pairs from .Modules.deps."""
  with open(os.path.join(build, '.Modules.deps')) as f:
    for line in f:
      m = re.match(r'auto/stamp-(\S+)\.ready:(.*)', line)
      if m:
        yield m.group(1), m.group(2).split()


def resolve(name: str, srcdir: str, vpath: list[str]) -> str | None:
  for d in vpath:
    path = os.path.join(d if os.path.isabs(d) else os.path.join(srcdir, d), name)
    if os.path.exists(path):
      return path
  return None


def run(tool: list[str], outdir: str, args: list[str]) -> tuple[int, str]:
  os.makedirs(outdir, exist_ok=True)
  p = subprocess.run(tool + ['-p', outdir + '/'] + args, capture_output=True, text=True)
  return p.returncode, p.stderr


def parity(build: str, out: str, jobs: int, lines: bool) -> bool:
  name = os.path.basename(os.path.normpath(build))
  v = make_vars(build, os.path.join(out, name, 'config'))
  vpath = v['VPATH'].split()
  always_inline = v['ALWAYS_INLINE'].split()
  jobs_list = []
  for mod, names in modules(build):
    found = [resolve(n, v['srcdir'], vpath) for n in names]
    files = [f for f in found if f is not None]
    if len(files) != len(found):
      print(f"{name}: {mod}: cannot find {names[found.index(None)]}")
      continue
    impl = re.split('-', os.path.basename(files[0]))[0].rsplit('.', 1)[0]
    args = (v['PREPROCESS_FLAGS'].split() + (['-i'] if impl in always_inline else [])
            + ['-e', v['PREPROCESS_PARTS'], '-s', '-h', mod, '-c', impl] + files)
    jobs_list.append((mod, args))

  failures = 0
  with concurrent.futures.ThreadPoolExecutor(jobs) as ex:
    results = ex.map(lambda j: (j[0], run(PREPROCESS, os.path.join(out, name, 'perl'), j[1]),
                                run(PYPROCESS, os.path.join(out, name, 'py'), j[1])), jobs_list)
    for mod, (pe, perr), (ye, yerr) in results:
      # Both tools may fail alike, e.g. on a stale build directory.
      if pe != ye or perr.strip() != yerr.strip():
        failures += 1
        print(f"{name}: {mod}: perl exit {pe}, pyprocess exit {ye}")
        for line in (perr + yerr).splitlines()[:6]:
          print("    " + line)

  cmd = FPPDIFF + (['-l'] if lines else []) + [
    os.path.join(out, name, 'perl'), os.path.join(out, name, 'py')]
  diff = subprocess.run(cmd, capture_output=True, text=True).stdout
  nfiles = len(os.listdir(os.path.join(out, name, 'perl')))
  reports = [l for l in diff.splitlines() if not l.startswith(' ')]
  nreordered = len([l for l in reports if l.endswith(': reordered')])
  ndiff = len(reports) - nreordered
  with open(os.path.join(out, name, 'fppdiff.txt'), 'w') as f:
    f.write(diff)
  see = f" (see {os.path.join(out, name, 'fppdiff.txt')})" if reports else ""
  print(f"{name}: {len(jobs_list)} modules, {nfiles} files, {failures} tool failures, "
        f"{ndiff} files differ, {nreordered} reordered{see}")
  return failures == 0 and ndiff == 0


def main(argv: list[str]) -> int:
  options, builds = getopt.getopt(argv, 'j:lo:')
  opts = dict(options)
  if not builds or '-o' not in opts:
    sys.exit("usage: parity.py [-j jobs] [-l] -o outdir builddir...")
  jobs = int(opts.get('-j', os.cpu_count() or 1))
  ok = True
  for build in builds:
    ok &= parity(build, opts['-o'], jobs, '-l' in opts)
  return 0 if ok else 1


sys.exit(main(sys.argv[1:]))
