"""
Building the module from the input files.

The Reader reads the blocks of top-level items of each file (see decl.blocks()) and implements what
they mean: it tracks the current section, drops disabled sections and '#if 0' blocks, and turns the
blocks into chunks of the Module.
"""

import bisect
import os
import re
from argparse import Namespace
from typing import TypedDict

from . import Error, Pos, log, tags
from .decl import Block, Decl, blocks, declaration, parse, tag_calls
from .module import ClassDef, Code, Function, Include, Module
from .source import Source, SourceSpan

_ZERO = re.compile(r'\(\s*0\s*\)|0')
_PART_EXT = re.compile(r'[^-]*-(.*)\.')
_FULL_SPEC = re.compile(r'template\s*<\s*>')


class _ChunkArgs(TypedDict):
  """The keyword arguments of a new chunk, see Reader._chunk()."""
  src: Source
  start: int
  section: str
  part: str
  part_ext: str
  code_start: int


class Reader:
  """Builds the Module from the input files."""
  def __init__(self, opts: Namespace) -> None:
    self.opts = opts
    self.module = Module()
    # The current section continues across input files.
    self.section = 'IMPLEMENTATION'
    self.part = ''
    self.skipping = False       # In a disabled section
    self.src: Source            # Set by read()
    self.tag_spans: list[SourceSpan] = []  # TAG_ENABLED() calls of src, see substitute_tags()
    self.part_ext = ''
    self.ifstack: list[tuple[int, int]] = []    # See directive()
    self.cond_depth = 0         # Depth of live #if* directives

  def log(self, msg: str) -> None:
    if self.opts.verbose:
      print(msg)

  #
  # Files
  #

  def read(self, src: Source) -> None:
    """Add source file src to the module."""
    root = parse(src)
    self.src = src
    self.tag_spans = tag_calls(src, root)
    self.ifstack = []
    self.cond_depth = 0
    if self.opts.per_file:
      # File "name-ext.cpp" goes to the implementation file part "ext".
      m = _PART_EXT.match(os.path.basename(src.path))
      self.part_ext = m.group(1) if m else ''
      self.module.impl_parts[self.part_ext] = True
    self.log(f"read file: '{src.path}'")
    eof = max(len(src.text) - 1, 0)
    for block in blocks(src, root):
      if block.unfinished and self.live:
        self.check_ifstack(eof)
        raise Error(src.pos(src.code_start(SourceSpan(block.start, block.end))),
                    "Unexpected end of file in block starting here")
      self.block(block)
    self.check_ifstack(eof)

  def check_ifstack(self, offset: int) -> None:
    if self.ifstack:
      raise Error(self.src.pos(offset), f"missing endif for {self.src.pos(self.ifstack[-1][1])}")

  #
  # Blocks
  #

  @property
  def live(self) -> bool:
    """Whether code at the current position is used (or dropped)."""
    return not self.skipping and not self.ignoring

  @property
  def ignoring(self) -> bool:
    return any(value == 1 for value, _ in self.ifstack)

  def block(self, block: Block) -> None:
    """Add a block to the module, by the kind of its first item."""
    if block.kind == 'section':
      self.section_marker(block)
      return
    if self.skipping:
      return
    if block.kind == 'directive':
      self.directive(block)
      return
    if self.ignoring or block.kind == 'disabled':
      return

    start, end = block.start, block.end
    # "// preprocess off" ... "// preprocess on" is copied as is, like a line with only "//-" (no
    # declaration), which ends the comments in front of it.
    decl = Decl('code') if block.kind == 'off' else declaration(self.src, block.decls)
    if decl.kind == 'code':
      self.code(start, end)
      return
    self.substitute_tags(start, end)
    if decl.kind == 'extension':
      self.extension(start, decl)
    elif decl.kind == 'function':
      self.function(start, end, decl)
    else:
      self.classdef(start, end, decl)

  def section_marker(self, block: Block) -> None:
    """
    A block with a section marker: "INTERFACE [tag]:" or "IMPLEMENTATION [tag]:".  With option -e,
    the tag is a tag expression that selects the section; without it, the tag names the
    implementation file part or the public header.  Like in the Perl version, the other text in the
    block (such as a comment after the marker) is code of the previous section if the new section
    is enabled, and the text in front of the marker only if the previous one is enabled too.
    """
    marker = block.span
    self.check_ifstack(marker.start)
    pos = self.src.pos(marker.start)
    rest = ([SourceSpan(block.start, marker.start)] if self.live else []) + [
      SourceSpan(marker.end, block.end)]
    old_section, old_part = self.section, self.part
    name, tag = block.section, block.tag
    self.section = name
    self.skipping = False
    opts = self.opts
    if opts.tags is None and name == 'INTERFACE':
      if tag is not None:
        if opts.header is not None and opts.header != tag:
          raise Error(pos, "all INTERFACE arguments and option -h must be consistent")
        opts.header = tag
    else:
      self.part = tag or ''
      if tag is not None and opts.tags is not None:
        self.skipping = not tags.evaluate(tag, opts.tags, pos)
        if self.skipping and (opts.verbose or opts.verbose_drop):
          print(f"Drop SECTION: [{tag}] from file {self.src.path}")
      if name == 'IMPLEMENTATION' and not opts.per_file and not self.skipping:
        self.module.impl_parts[self.part] = True

    text = ''.join(self.src.slice(span) for span in rest)
    if self.live and text.strip():
      self.module.add(Code(text, **self._chunk(rest[0].start, rest[-1].end, section=old_section,
                                               part=old_part)))

  def directive(self, block: Block) -> None:
    """
    A block with a preprocessor directive.  Code in '#if 0' blocks is dropped.
    self.ifstack only tracks conditionals from the outermost '#if 0' on, as (value, offset) pairs:
    value 1 is an ignored '#if 0' branch, -1 its '#else' branch, 0 any other conditional (which is
    passed through as code).
    """
    start, end, span = block.start, block.end, block.span
    name, cond = self.src.directive(span)
    zero = _ZERO.fullmatch(cond) is not None
    stack = self.ifstack
    text = None
    if name == 'if' and zero:
      stack.append((1, span.start))
      return
    if stack and name in ('if', 'ifdef', 'ifndef'):
      stack.append((0, span.start))
      if self.ignoring:
        return
    elif stack and name in ('else', 'elif'):
      ignoring = self.ignoring
      value, pos = stack.pop()
      if name == 'elif' and value == 1:
        # '#elif' right after an '#if 0' branch: '#elif 0' keeps ignoring, otherwise it becomes
        # '#if' and the rest passes through as code.
        if zero:
          stack.append((1, pos))
          return
        stack.append((0, pos))
        if self.ignoring:
          return
        text = re.sub(r'(#\s*)elif', r'\1if', self.src.slice(SourceSpan(start, end)), 1)
        name = 'if'
      else:
        stack.append((-value, pos))
        if ignoring:
          return
    elif stack and name == 'endif':
      value, _ = stack.pop()
      if self.ignoring or value:
        return
    elif self.ignoring:
      return
    elif name == 'include' and self.cond_depth == 0:
      inc = re.match(r'\s*([<"][^>"]+[>"])', cond)
      if inc:
        include = self.module.add(Include(name=inc.group(1),
                                          text=self.src.slice(SourceSpan(start, end)),
                                          **self._chunk(start, end, span.start)))
        self.module.includes[include.name] = include
        self.log(f"INCLUDE: {include.name}")
        return

    # Conditionals around #include keep it in place (as code).
    if name in ('if', 'ifdef', 'ifndef'):
      self.cond_depth += 1
    elif name == 'endif':
      self.cond_depth = max(self.cond_depth - 1, 0)
    self.code(start, end, text)

  def code(self, start: int, end: int, text: str | None = None) -> None:
    """Code that preprocess copies to the implementation file."""
    if text is None:
      self.substitute_tags(start, end)
      text = self.src.slice(SourceSpan(start, end))
    if text.strip():
      self.module.add(Code(text, **self._chunk(start, end)))

  def substitute_tags(self, start: int, end: int) -> None:
    """Replace the TAG_ENABLED(expr) calls in [start, end) by true or false."""
    src = self.src
    for i in range(bisect.bisect_left(self.tag_spans, (start,)), len(self.tag_spans)):
      s, e = self.tag_spans[i]
      if s >= end:
        break
      expr = src.text[src.text.index('(', s, e) + 1:e - 1]
      value = tags.evaluate(expr, self.opts.tags or set(), src.pos(s))
      src.substitute(SourceSpan(s, e), f"{'true' if value else 'false'} /* = {src.text[s:e]} */")

  def _chunk(self, start: int, end: int, code_start: int | None = None, section: str | None = None,
             part: str | None = None) -> _ChunkArgs:
    """Keyword arguments for a new chunk [start, end)."""
    part = self.part if part is None else part
    return dict(src=self.src, start=start, section=section or self.section, part=part,
                part_ext=self.part_ext if self.opts.per_file else part,
                code_start=(code_start if code_start is not None
                            else self.src.code_start(SourceSpan(start, end))))

  #
  # Classes
  #

  def classdef(self, start: int, end: int, decl: Decl) -> None:
    """A class definition, a forward declaration or a typedef."""
    syntax = decl.syntax if decl.kind == 'class' else decl.kind
    cls = ClassDef(decl.name, syntax, self.src.slice(SourceSpan(start, end)),
                   **self._chunk(start, end))
    if decl.kind == 'class':
      cls.brace = decl.brace
      cls.head = self.src.slice(SourceSpan(start, decl.brace))
      cls.body = self.src.slice(SourceSpan(decl.brace, decl.close))
      cls.tail = self.src.slice(SourceSpan(decl.close, end))
      cls.has_bases = decl.has_bases
      cls.is_template = decl.is_template
    self.module.add(cls)
    if syntax != 'forward':
      self.module.classes[cls.name] = cls
    self.log(f"CLASSDEF: {cls.name} [{syntax}]")

  def extension(self, start: int, decl: Decl) -> None:
    """
    EXTENSION class Name : bases { members };  adds the bases and members to the definition of class
    Name.
    """
    src = self.src
    pos = src.pos(src.code_start(SourceSpan(start, decl.body.start)))
    cls = self.module.classes.get(decl.name)
    if cls is None or not cls.head:
      raise Error(pos, "Class extension for undefined class " + decl.name)

    if decl.bases:
      colon, end = decl.bases
      cls.head += self.line_directive(src, colon) + (
        ',' if cls.has_bases else ':') + src.slice(SourceSpan(colon + 1, end))
      if not cls.bases_cont:
        # Continue the class head after the added bases.
        assert cls.brace is not None    # A class with a head
        cls.bases_cont = self.line_directive(cls.src, cls.brace)
      cls.has_bases = True

    cls.body += "\nprivate: // EXTENSION\n"
    first, last = decl.body
    nl = src.text.find('\n', first, last)
    indent = nl < 0 or src.text[first:nl].strip() != ''
    cls.body += self.line_directive(src, first, indent) + src.slice(decl.body)

  def line_directive(self, src: Source, offset: int, indent: bool = True) -> str:
    """
    A #line directive for offset (if line numbers are on), followed by blanks up to the column of
    offset, so that it can be followed by text.
    """
    if not self.opts.header_lines:
      return ''
    col = offset - (src.text.rfind('\n', 0, offset) + 1)
    return f'\n#line {src.line(offset)} "{src.path}"\n' + (' ' * col if indent else '')

  #
  # Functions
  #

  def function(self, start: int, end: int, decl: Decl) -> None:
    src = self.src
    func = Function(name=decl.name, cls=decl.cls, class_targs=decl.class_targs,
                    func_targs=decl.func_targs, assign=decl.assign, **self._chunk(start, end))
    cuts = self._specifiers(func, decl, func.diag_pos)
    func.pretext = src.cut(SourceSpan(start, decl.name_start), cuts)
    func.args = src.cut(decl.args, decl.virt_specs)
    func.args_def = src.cut(decl.args, decl.virt_specs + decl.default_args)
    func.virt_spec = ''.join(' ' + src.slice(span) for span in decl.virt_specs)
    func.posttext = src.slice(SourceSpan(decl.args.end, end))
    self.module.add(func)
    self._register(func, decl.signature)

  def _specifiers(self, func: Function, decl: Decl, pos: Pos) -> list[SourceSpan]:
    """
    Interpret the specifiers in front of the function: FPP keywords, inline, static, template
    heads...  Returns the spans to cut.
    """
    member = func.is_member
    if member:
      func.visibility = 'private'
      if '::' in func.cls and func.cls not in self.module.classes:
        self._nested_class(func)

    cuts = []
    templates = []
    seen_inline = seen_visibility = False
    for i, (kind, value, span) in enumerate(decl.specs):
      if kind in ('visibility', 'implement'):
        if kind == 'visibility' and not member:
          raise Error(pos, "visibility specifier on non-member function")
        if seen_visibility:
          raise Error(pos, "only one visibility specifier allowed")
        if member and i != 0:
          raise Error(pos, "visibility specifier must come first")
        seen_visibility = True
        if kind == 'implement':
          func.visibility = 'implementation_only'
          func.default_impl = value == 'IMPLEMENT_DEFAULT'
          func.override_impl = value == 'IMPLEMENT_OVERRIDE'
        else:
          assert isinstance(value, str)
          func.visibility = value.lower()
      elif kind == 'keyword' and value in ('inline', 'constexpr'):
        seen_inline = True
        func.constexpr |= value == 'constexpr'
        func.inline |= self.opts.inline or func.constexpr
      elif kind == 'keyword' and value == 'static':
        func.static = True
        if not member:
          func.visibility = 'static'
          func.hide = True
      elif kind == 'keyword' and value in ('virtual', 'explicit'):
        setattr(func, value, True)
      elif kind == 'template':
        assert isinstance(value, tuple)
        templates.append(value)
      elif kind == 'requires':
        assert isinstance(value, str)
        func.requires += value
      elif kind == 'attribute':
        assert isinstance(value, str)
        func.attributes.append(value)
      elif seen_inline and kind == 'needs':
        assert isinstance(value, list)
        func.needs = value
      elif seen_inline and kind == 'inline_specifier':
        if value == 'NOEXPORT':
          func.hide = True
        else:                   # ALWAYS_INLINE
          func.inline = func.always_inline = True
      else:
        continue                # Not handled here: stays in the text
      cuts.append(span)

    self._templates(func, templates, pos)
    if func.full_specialization and seen_inline:
      func.inline = True
    if not func.inline:
      func.needs = []
    return cuts

  def _templates(self, func: Function, templates: list[tuple[str, str]], pos: Pos) -> None:
    """
    Assign the template heads to the class and the function: the first one belongs to the class if
    the function is a member of a class template.
    """
    if not templates:
      return
    func.full_specialization = all(_FULL_SPEC.fullmatch(d) for d, _ in templates)
    cls = self.module.classes.get(func.cls)
    if func.is_member and cls is not None and cls.is_template:
      func.class_template = templates.pop(0)
    if templates:
      func.func_template = templates.pop(0)
    if templates:
      raise Error(pos, "Too many template specs")

  def _nested_class(self, func: Function) -> None:
    """
    Members of a nested class (Outer::Inner) that is not defined in the module: define the class on
    the fly, so that its inline members are handled.
    """
    top = self.module.classes.get(func.cls.split('::')[0])
    cls = ClassDef(func.cls, 'class', nested=True, is_template=func.class_targs != '',
                   **self._chunk(func.start, func.start, section=top.section if top else None))
    self.module.add(cls)
    self.module.classes[cls.name] = cls

  def _register(self, func: Function, signature: str) -> None:
    """Add the function to its class and check IMPLEMENT_DEFAULT pairs."""
    module = self.module
    pos = func.diag_pos
    if func.is_member:
      if '::' in func.cls and func.visibility != 'implementation_only':
        raise Error(pos, "Limitation: Only predeclared members supported for nested classes.  "
                    "Use IMPLEMENT")
      if func.cls not in module.classes:
        raise Error(pos, f"Class {func.cls} has not been declared")
    module.funcs_of(func.cls).append(func)

    key = func.full_name + func.func_targs + signature
    other = module.functions.get(key)
    if other is None:
      module.functions[key] = func
    elif other.default_impl or func.default_impl:
      default, impl = (other, func) if other.default_impl else (func, other)
      default.printed = True    # Skip the default implementation
      impl.overrides_default = default
      module.functions[key] = default
      if not impl.override_impl:
        log.warning("%s: Function %s overrides an IMPLEMENT_DEFAULT function but does not use "
                    "IMPLEMENT_OVERRIDE", impl.diag_pos, impl.full_name)
    self.log(f"FUNC: {func.full_name}")
