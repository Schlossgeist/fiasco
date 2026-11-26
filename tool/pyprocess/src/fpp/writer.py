"""
Generating the output files: the public header, the private header and the implementation file(s).

Inline functions are exported in the order of their dependencies (NEEDS).  They are scheduled while
their declarations are printed (handle_inline()), so the order in which the output functions run
matters: first the public header, then the private header, then the implementation files.
"""

import re
from argparse import Namespace
from collections.abc import Iterable, Sequence
from typing import TypeAlias

from . import Error, log
from .module import Chunk, ClassDef, Code, Function, Include, Module

HEADER = "// AUTOMATICALLY GENERATED -- DO NOT EDIT!         -*- c++ -*-\n\n"

_LEADING_LAYOUT = re.compile(r'(?:\s+|//[^\n]*|/\*.*?\*/)*', re.S)
_BLANK_LINES = re.compile(r'\n(?:[ \t]*\n)+')
_LINE_START = re.compile(r'(?m)^(?!\Z)')
# Remove 'inline' from member function declarations (not variables) when -i is off.
_INLINE = re.compile(r'\binline\b[ \t]*(?=[^;{=]*\()')

# What a NEEDS entry names, see Generator.lookup()
Needed: TypeAlias = ClassDef | Include | Function


def banner(text: str) -> str:
  return f"\n//\n// {text}\n//\n\n"


def prepend(text: str, *words: str) -> str:
  """Insert the non-empty words in front of the first code in text (after comments)."""
  prefix = ''.join(w + ' ' for w in words if w)
  m = _LEADING_LAYOUT.match(text)
  assert m is not None          # It matches the empty string, too
  n = m.end()
  return text[:n] + prefix + text[n:]


class Writer:
  """
  The text of one output file.  A banner (see banner()) is printed only if some output follows it.
  """
  def __init__(self, line_numbers: bool) -> None:
    self.out: list[str] = []
    self.line_numbers = line_numbers
    self.indent = 0
    self._banner = ''
    self._banner_indent = 0

  def set_banner(self, text: str) -> None:
    self._banner = text
    self._banner_indent = self.indent

  def clear_banner(self) -> None:
    self._banner = ''

  def write(self, text: str) -> None:
    if self._banner:
      b, self._banner = self._banner, ''
      self._put(b, self._banner_indent)
    self._put(text, self.indent)

  def _put(self, text: str, indent: int) -> None:
    if not self.line_numbers:
      text = _BLANK_LINES.sub('\n\n', text)
    if indent:
      text = _LINE_START.sub(' ' * indent, text)
    self.out.append(text)

  def raw(self, text: str) -> None:
    self.out.append(text)

  def line(self, line: int, path: str) -> None:
    """A #line directive (if line numbers are on)."""
    if self.line_numbers:
      self.write('')
      self.out.append(f'#line {line} "{path}"\n')

  def text(self) -> str:
    return ''.join(self.out)


class Generator:
  """Generates the output files of a module."""
  def __init__(self, module: Module, opts: Namespace) -> None:
    self.module = module
    self.opts = opts
    self.impl_funcs = [c for c in module.implementation if isinstance(c, Function)]
    self.w: Writer              # Set by the output functions
    # Exported inline functions and the classes they need, in order.
    self.public: dict[Needed, bool] = {}        # Used as ordered sets
    self.private: dict[Needed, bool] = {}
    self.unit: dict[Needed, bool] = {}
    # The (NEEDS entry, function) pairs reported by -w, see lookup()
    self.warned: set[tuple[str, Function]] = set()

  #
  # Output files
  #

  def public_header(self) -> str:
    m = self.module
    w = self.w = Writer(self.opts.header_lines)
    w.raw(HEADER + "#pragma once\n")
    for c in m.interface:
      if isinstance(c, Include):
        self.print_code(c)

    w.set_banner(banner("INTERFACE definition follows"))
    for c in m.interface:
      if isinstance(c, ClassDef) and c.syntax == 'forward':
        self.print_classdecl(c)
    for c in m.interface:
      if isinstance(c, Function):
        self.print_funcdef(c)
      elif isinstance(c, ClassDef):
        self.print_classdecl(c)
      elif not isinstance(c, Include):
        self.print_code(c)

    for f in self.impl_funcs:
      if not f.is_member and not f.static:
        self.print_funcdecl(f)

    templates = [f for f in self.impl_funcs
                 if f.is_generic_template and f not in self.public and self.is_public_template(f)]
    if self.public or templates:
      w.set_banner(banner("IMPLEMENTATION includes follow (for use by inline functions/templates)"))
      for c in m.implementation:
        if isinstance(c, Include) and (templates or c.needed_inline):
          self.print_code(c)
      w.set_banner(banner("IMPLEMENTATION of inline functions (and needed classes)"))
      self.print_inlines(self.public)

    w.set_banner(banner("IMPLEMENTATION of function templates"))
    for f in templates:
      self.print_funcdef(f)
    return w.text()

  def is_public_template(self, f: Function) -> bool:
    """Whether template f goes to the public header."""
    if not f.is_member:
      return f.visibility in ('free', 'implementation_only')
    cls = self.module.classes[f.cls]
    return cls.in_interface or cls in self.public

  def private_header(self, public_include: str) -> str:
    m = self.module
    w = self.w = Writer(self.opts.header_lines)
    w.raw(HEADER + f'#pragma once\n#include "{public_include}"\n')
    for c in m.implementation:
      if isinstance(c, Include):
        self.print_code(c)

    w.set_banner(banner("INTERFACE internal declaration follows"))
    # Forward declarations first (the sort is stable)
    for c in sorted((c for c in m.implementation if isinstance(c, ClassDef)),
                    key=lambda c: c.syntax != 'forward'):
      self.print_classdecl(c)

    w.set_banner(banner("IMPLEMENTATION of inline functions follows"))
    self.print_inlines(self.private)

    w.set_banner(banner("IMPLEMENTATION of function templates"))
    for f in self.impl_funcs:
      if (f.is_generic_template and f not in self.public and f not in self.private
          and not self.is_public_template(f)):
        self.print_funcdef(f)
    return w.text()

  def implementation(self, part: str, includes: list[str]) -> tuple[str, bool]:
    """The implementation file for part, and whether it is empty: without code and functions."""
    w = self.w = Writer(self.opts.lines)
    w.raw(HEADER + ''.join(f'#include "{i}"\n' for i in includes) + "\n")
    chunks = [c for c in self.module.implementation if c.part_ext == part]

    w.set_banner(banner("INTERFACE implementation function declaration follows"))
    for f in chunks:
      if isinstance(f, Function) and not f.is_member and f.static:
        self.print_funcdecl(f)

    w.set_banner(banner("IMPLEMENTATION follows"))
    empty = True
    # Code first, so that private inline functions see static variables.
    for c in chunks:
      if type(c) is Code:
        self.print_code(c)
        empty = False
    self.print_inlines(o for o in self.unit if o.part_ext == part)
    for f in chunks:
      if isinstance(f, Function) and not f.is_generic_template:
        self.print_funcdef(f)
        empty = False
    return w.text(), empty

  #
  # Printing chunks
  #

  @staticmethod
  def first_print(chunk: Chunk) -> bool:
    """Mark chunk as printed; returns False if it was printed before."""
    if chunk.printed:
      return False
    chunk.printed = True
    return True

  def print_code(self, chunk: Code) -> None:
    if self.first_print(chunk):
      self.w.line(chunk.line, chunk.file)
      self.w.write(chunk.text)

  def print_classdecl(self, cls: ClassDef) -> None:
    if not self.first_print(cls):
      return
    w = self.w
    if cls.nested:
      # Nothing to print, but its inline functions must be handled.
      for f in cls.funcs:
        self.print_funcdecl(f)
      return

    w.line(cls.line, cls.file)
    if not cls.expands:
      w.write(cls.text)
      return

    text = cls.head + cls.bases_cont + cls.body
    w.write(text if self.opts.inline else _INLINE.sub('', text))
    for vis in ('public', 'protected', 'private'):
      w.set_banner(f"\n{vis}:")
      w.indent += 2
      for f in cls.funcs:
        if f.visibility == vis:
          self.print_funcdecl(f)
      w.indent -= 2
      w.clear_banner()
    for f in cls.funcs:
      if f.visibility == 'implementation_only':
        self.print_funcdecl(f)
    w.write(cls.tail)

  def print_funcdecl(self, f: Function) -> None:
    """Print the declaration of f (inside its class)."""
    if f.visibility != 'implementation_only':
      text = prepend(f.pretext, f.func_template[0] if f.func_template else '', f.requires,
                     *f.attributes, 'virtual' if f.virtual else '', 'static' if f.static else '',
                     'explicit' if f.explicit else '',
                     'constexpr' if f.constexpr else 'inline' if f.inline else '')
      text += f.name + f.args
      # The #line is for the first line with code or comments.
      lead = len(text) - len(text.lstrip())
      self.w.write("\n")
      self.w.line(f.line + text.count('\n', 0, lead), f.file)
      self.w.write(text.strip() + f.virt_spec + (" = " + f.assign if f.assign else "") + ";\n")
    if f.inline:
      self.handle_inline(f)

  def print_funcdef(self, f: Function) -> None:
    """Print the definition of f."""
    if f.override_impl and not f.overrides_default:
      raise Error(f.diag_pos, f"No default implementation for {f.full_name} found")
    if f.assign or not self.first_print(f):
      return
    text = prepend(f.pretext, f.class_template[1] if f.class_template else '',
                   f.func_template[1] if f.func_template else '', f.requires, *f.attributes,
                   'static' if f.static and not f.is_member else '',
                   ('constexpr' if f.constexpr else 'inline') if f.inline else '',
                   'ALWAYS_INLINE' if f.always_inline else '')
    name = (f.cls + f.class_targs + '::' if f.is_member else '') + f.name
    self.w.write("\n")
    self.w.line(f.line, f.file)
    self.w.write(text + name + f.func_targs + f.args_def + f.posttext)

  def print_inlines(self, objects: Iterable[Chunk]) -> None:
    objects = list(objects)
    for c in objects:
      if isinstance(c, ClassDef) and not c.in_interface:
        self.print_classdecl(c)
    for f in objects:
      if isinstance(f, Function):
        self.print_funcdef(f)

  #
  # Inline functions and their dependencies
  #

  def lookup(self, item: str, context: Function) -> Sequence[Needed]:
    """
    The class, include or inline functions that a NEEDS entry names.  Returns a list (overloaded
    inline functions have the same name).
    """
    m = self.module
    if item in m.classes:
      return [m.classes[item]]
    if item in m.includes:
      m.includes[item].needed_inline = True
      return [m.includes[item]]
    cls, _, name = item.rpartition('::')
    funcs = [f for f in m.funcs_of(cls) if f.name == name]
    found = [f for f in funcs if f.inline]
    if not found:
      if not funcs:
        raise Error(context.diag_pos, f"Cannot find {item}")
      # handle_inline() looks up the NEEDS of a function more than once.
      if self.opts.warn_no_inline and (item, context) not in self.warned:
        self.warned.add((item, context))
        log.warning("%s: Cannot find inline code for %s", context.diag_pos, item)
    return found

  def known(self, item: Needed, func: Function) -> bool:
    """Whether item is already visible where function func is exported."""
    if isinstance(item, Function) and item.hide and not func.hide:
      kind = 'static' if item.visibility == 'static' else 'NOEXPORT'
      raise Error(func.diag_pos, f"Nonhidden function {func.full_name} depends on hidden "
                  f"function {item.full_name} ({kind})")
    return (item in self.public or (self.goes_private(func) and item in self.private)
            or (func.hide and item in self.unit))

  def goes_private(self, func: Function) -> bool:
    """Whether inline function func is exported only to the private header."""
    return func.visibility == 'private' or (
      func.is_member and not self.module.classes[func.cls].in_interface)

  def handle_inline(self, func: Function) -> None:
    """
    Schedule inline function func and everything it needs (NEEDS) for output: in the implementation
    file if it is hidden, in the private header if it is private, else in the public header.
    """
    order = self.unit if func.hide else self.private if self.goes_private(func) else self.public
    waiting: set[Needed] = set()    # Functions waiting for their dependencies, see visit()

    def visit(obj: Needed) -> None:
      """Schedule obj after the objects it needs (depth first)."""
      if self.known(obj, func):
        return
      if isinstance(obj, Function):
        waiting.add(obj)
        # What obj needs: its class, and its NEEDS entries.
        deps = list(self.lookup(obj.cls, obj) if obj.is_member else ())
        # NEEDS[f] of an overload of f also names the function itself.
        deps += [o for item in obj.needs for o in self.lookup(item, obj) if o is not obj]
        for dep in deps:
          if not self.known(dep, func):
            if dep in waiting:
              raise Error(obj.diag_pos, f"Function {_name(obj)} NEEDS {_name(dep)}, which "
                          "circularly depends on it")
            visit(dep)
        waiting.remove(obj)
      order[obj] = True

    visit(func)


def _name(obj: Needed) -> str:
  return obj.full_name if isinstance(obj, Function) else obj.name
