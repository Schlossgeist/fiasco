"""
The top-level items of a file and their declarations, with the outline grammar of tree-sitter-fpp
(fpp_outline).

parse() parses a whole file.  The outline grammar does not look into brace groups (function bodies,
class bodies, initializers), directives, '#if 0' blocks and '// preprocess off' regions, so
unexpanded macros and other code tree-sitter cannot parse there do not confuse it.  Fiasco's
attribute macros (FIASCO_INIT, NO_INSTRUMENT, ...; see ATTRIBUTE_MACROS) appear unexpanded in
function heads, and tree-sitter would take them for types or names, so parse() blanks them.

blocks() groups the top-level items of the tree into blocks of whole lines, and declaration()
analyzes the declarations of a block; it returns a Decl with source offsets.  All output text comes
from the original source, never from the blanked copy.
"""

import re
import sys
from collections.abc import Iterator, Sequence
from dataclasses import KW_ONLY, dataclass, field
from typing import TypeAlias

from . import Error
from .source import Source, SourceSpan

try:
  import tree_sitter
  import tree_sitter_fpp
  _LANGUAGE = tree_sitter.Language(tree_sitter_fpp.language_fpp_outline())
except (ImportError, AttributeError) as e:
  sys.exit(f"pyprocess: {e}; install tree-sitter and tree-sitter-fpp with the fpp_outline "
           "grammar (see tool/pyprocess/README.md)")

Node: TypeAlias = tree_sitter.Node

_PARSER = tree_sitter.Parser(_LANGUAGE)
_NOT_NEWLINE = re.compile(r'[^\n]')
_TAG_ENABLED = re.compile(r'\bTAG_ENABLED\s*\(')
_PAREN = {'(': 1, ')': -1}
_TRAILING_CV = re.compile(r'(?:const|volatile)+$')
_WORD = re.compile(r'\w')
# Tokens whose text may contain TAG_ENABLED() calls
_OPAQUE_TEXT = frozenset(('preproc_line', 'fiasco_preprocess_off'))
# Tokens that tree-sitter splits into several leaves
_LITERALS = frozenset(('raw_string_literal',))

# The section marker nodes and the names of their sections
_SECTIONS = {'fiasco_interface_section': 'INTERFACE',
             'fiasco_implementation_section': 'IMPLEMENTATION'}
# The kinds of the top-level items by node type (see Block); other nodes are declarations
_KINDS = {'preproc_line': 'directive', 'preproc_disabled': 'disabled',
          'fiasco_preprocess_off': 'off', **{t: 'section' for t in _SECTIONS}}
_MAGIC = re.compile(r'//-\s*')
_PREPROCESS_ON = re.compile(r'//\s*preprocess on\s*$')

# The specifiers in front of a function, by node type, and the kind of their specs entry (see
# _Analyzer.specifiers()): the FPP specifiers, and those whose value is their text on one line
_FPP_SPECIFIERS = {'fiasco_visibility_specifier': 'visibility',
                   'fiasco_implement_specifier': 'implement',
                   'fiasco_inline_specifier': 'inline_specifier'}
_FLAT_SPECIFIERS = {'requires_clause': 'requires', 'attribute_specifier': 'attribute',
                    'attribute_declaration': 'attribute', 'alignas_qualifier': 'attribute'}
# C++ keywords in front of a function that preprocess handles itself
_KEYWORDS = frozenset(('inline', 'constexpr', 'static', 'virtual', 'explicit'))
# Keywords that must not end up in the output
_FPP_KEYWORDS = frozenset(('PUBLIC', 'PROTECTED', 'PRIVATE', 'IMPLEMENT', 'IMPLEMENT_DEFAULT',
                           'IMPLEMENT_OVERRIDE', 'EXTENSION'))

# Fiasco's attribute macros (initcalls.h, std_macros.cpp, ...), which expand to GCC attributes or to
# nothing, e.g. "static FIASCO_INIT void Foo::init()" or
# "Context * NO_INSTRUMENT Switch_lock::lock_owner()".  parse() blanks them, and the arguments of
# those in _MACROS_WITH_ARGS ("FIASCO_INIT_CPU_SFX(x)"), also in comments and literals, where blanks
# change nothing.
_MACROS_WITH_ARGS = frozenset(('FIASCO_INIT_SFX', 'FIASCO_INIT_CPU_SFX'))
ATTRIBUTE_MACROS = _MACROS_WITH_ARGS | frozenset((
  'FIASCO_INIT', 'FIASCO_INIT_CPU', 'FIASCO_INIT_AND_PM', 'FIASCO_INIT_CPU_AND_PM',
  'FIASCO_FLATTEN', 'FIASCO_PURE', 'FIASCO_CONST', 'FIASCO_NOINLINE', 'FIASCO_FASTCALL',
  'FIASCO_LONGCALL', 'FIASCO_ARM_THUMB2_NO_FRAME_PTR', 'NO_INSTRUMENT'))
_ATTRIBUTE_MACRO = re.compile(rf"\b(?:(?:{'|'.join(sorted(_MACROS_WITH_ARGS))})\s*\([^()]*\)"
                              rf"|(?:{'|'.join(sorted(ATTRIBUTE_MACROS))})\b)")

_CLASS_TYPES = {'class_specifier': 'class', 'struct_specifier': 'struct',
                'union_specifier': 'union', 'enum_specifier': 'enum'}
# What follows the head of a function definition, by node type, and the assigned value (see
# _Analyzer.body_start())
_CLAUSES = {'default_method_clause': 'default', 'delete_method_clause': 'delete',
            'pure_virtual_clause': '0', 'field_initializer_list': None, 'compound_statement': None,
            'try_statement': None}
# Node types of the unqualified name of a function
_NAMES = frozenset(('identifier', 'field_identifier', 'destructor_name', 'operator_name',
                    'operator_cast', 'template_function', 'template_method'))


#
# Parsing
#

def parse(src: Source) -> Node:
  """
  Parse the source file; returns the root node.  The parser sees the attribute macros as blanks,
  and every character as one byte, so node offsets are offsets into src.text.
  """
  text = _ATTRIBUTE_MACRO.sub(lambda m: _NOT_NEWLINE.sub(' ', m.group()), src.text)
  return _PARSER.parse(text.encode('ascii', 'replace')).root_node


def tag_calls(src: Source, root: Node) -> list[SourceSpan]:
  """
  The spans of the TAG_ENABLED(...) calls in the tree root, in source order: the fiasco_tag_enabled
  tokens, and the calls in the text of directives and of '// preprocess off' regions.
  """
  if 'TAG_ENABLED' not in src.text:
    return []
  spans = []
  cursor = root.walk()
  while True:
    node = cursor.node
    assert node is not None
    if node.type == 'fiasco_tag_enabled':
      spans.append(_span(node))
    elif node.type in _OPAQUE_TEXT:
      for m in _TAG_ENABLED.finditer(src.text, node.start_byte, node.end_byte):
        depth = 0
        for i in range(m.end() - 1, node.end_byte):
          depth += _PAREN.get(src.text[i], 0)
          if depth == 0:
            spans.append(SourceSpan(m.start(), i + 1))
            break
    if not cursor.goto_first_child():
      while not cursor.goto_next_sibling():
        if not cursor.goto_parent():
          return sorted(spans)


#
# Blocks
#

@dataclass(slots=True)
class Block:
  """
  A block of whole lines [start, end), see blocks().  kind and span are those of its first item:
  section (a section marker), directive, disabled (the text after '#if 0'), off ('// preprocess off'
  up to '// preprocess on'), magic (a '//-' comment) or decl (a declaration).
  """
  start: int
  end: int
  kind: str
  span: SourceSpan
  section: str = ''             # A section marker: the name of its section and its tag
  tag: str | None = None
  decls: list[Node] = field(default_factory=list)  # The declarations, see declaration()
  unfinished: bool = False      # Ends in an unfinished declaration


def blocks(src: Source, root: Node) -> Iterator[Block]:
  """
  The blocks of the top-level items in tree root, like in the Perl version: a block starts after the
  previous one and ends at the end of the line of its last item, so it has the comments in front of
  it.  Items that share a line belong to the same block, and so do the items after an unfinished
  declaration (one that ends in a missing token or not with ';' or '}', e.g. after an unexpanded
  macro), up to the end of a finished one, and a ';' after a class.  Only the last block may be
  unfinished.
  """
  block: Block | None = None
  for node in root.children:
    kind = _kind(src, node)
    if kind is None:
      continue
    if block is None or not (node.start_byte < block.end or kind != 'section' and (
        block.unfinished or node.type == ';' or node.is_missing)):
      if block is not None:
        yield block
      block = Block(block.end if block is not None else 0, 0, kind, _span(node))
      if kind == 'section':
        brackets = [c for c in node.children if c.type in ('[', ']')]
        block.section = _SECTIONS[node.type]
        if len(brackets) == 2:
          block.tag = src.text[brackets[0].end_byte:brackets[1].start_byte].strip()
    if node.end_byte > node.start_byte:
      # To the end of the node's last line (the text ends with a newline, see Source)
      block.end = max(block.end, src.text.index('\n', node.end_byte - 1) + 1)
    if kind == 'decl':
      block.unfinished = _unfinished(src, node)
      if node.is_named:
        block.decls.append(node)
    elif kind == 'off':
      block.unfinished = not _PREPROCESS_ON.search(src.text, node.start_byte, node.end_byte)
  if block is not None:
    yield block


def _kind(src: Source, node: Node) -> str | None:
  """The kind of an item, or None if the node is no item (a comment, except '//-')."""
  if node.type == 'comment':
    return 'magic' if _MAGIC.fullmatch(src.text, node.start_byte, node.end_byte) else None
  return _KINDS.get(node.type, 'decl')


def _unfinished(src: Source, node: Node) -> bool:
  """Whether a declaration ends in a missing token, or not with ';' or '}'."""
  while kids := [k for k in node.children if k.type != 'comment']:
    node = kids[-1]
  return node.is_missing or src.text[node.end_byte - 1] not in ';}'


#
# Declarations
#

# A specifier in front of a function, see _Analyzer.specifiers()
Spec: TypeAlias = tuple[str, str | list[str] | tuple[str, str], SourceSpan]


@dataclass(eq=False, slots=True)
class Decl:
  """
  The result of declaration().  Depending on the kind:

  code       Nothing preprocess needs to know.
  class      A definition: name, syntax (class, struct, union, enum), is_template, has_bases, brace
             (offset of '{'), close (offset of the closing '}').
  forward    A forward declaration: name.
  typedef    A typedef or alias declaration: name.
  extension  EXTENSION class: name, bases (span of ': bases', or None), body (span between the
             braces).
  function   See _Analyzer.function().
  """
  kind: str
  _: KW_ONLY
  name: str = ''
  # class
  syntax: str = ''
  is_template: bool = False
  has_bases: bool = False
  brace: int = 0
  close: int = 0
  # extension
  bases: SourceSpan | None = None
  body: SourceSpan = SourceSpan(0, 0)
  # function
  specs: list[Spec] = field(default_factory=list)
  name_start: int = 0
  cls: str = ''
  class_targs: str = ''
  func_targs: str = ''
  args: SourceSpan = SourceSpan(0, 0)
  virt_specs: list[SourceSpan] = field(default_factory=list)
  default_args: list[SourceSpan] = field(default_factory=list)
  assign: str | None = None
  signature: str = ''


def _span(node: Node) -> SourceSpan:
  return SourceSpan(node.start_byte, node.end_byte)


def _field(node: Node | None, name: str) -> Node | None:
  return node.child_by_field_name(name) if node else None


def _leaves(node: Node) -> Iterator[Node]:
  """The leaves of the tree node, in source order."""
  if not node.child_count:
    yield node
  for child in node.children:
    yield from _leaves(child)


def _declared_type(node: Node | None) -> Node | None:
  """The type name declared by a typedef declarator."""
  while node and node.type != 'type_identifier':
    node = _field(node, 'declarator') or next(iter(node.named_children), None)
  return node


def _function_declarator(node: Node | None) -> Node | None:
  """
  Find the function declarator below the declarator of a function definition, through pointer and
  reference declarators (functions that return pointers or references).  Conversion operators have
  no function declarator; their parameter list is in an abstract function declarator inside the
  operator_cast node.
  """
  while node:
    if node.type in ('function_declarator', 'abstract_function_declarator'):
      return node
    if node.type in ('pointer_declarator', 'reference_declarator', 'attributed_declarator'):
      node = node.named_children[-1]
    elif node.type == 'qualified_identifier':
      node = _field(node, 'name')
    elif node.type in ('init_declarator', 'operator_cast', 'abstract_pointer_declarator',
                       'abstract_reference_declarator'):
      node = _field(node, 'declarator')
    else:
      return None
  return None


def _unqualified_name(node: Node | None) -> Node | None:
  """The last component of a qualified name."""
  while node and node.type == 'qualified_identifier':
    node = _field(node, 'name')
  return node


@dataclass(slots=True)
class _Analyzer:
  """Declaration analyzer for a single source file."""
  src: Source

  def text(self, node: Node) -> str:
    return self.src.text[node.start_byte:node.end_byte]

  def tokens(self, node: Node, end: int | None = None) -> Iterator[Node]:
    """
    The tokens of node (that end at or before offset end), without comments.  Brace groups are
    single tokens, so their contents never count.
    """
    if node.type == 'comment' or node.is_missing:
      return
    if not node.child_count or node.type in _LITERALS:
      if end is None or node.end_byte <= end:
        yield node
      return
    for child in node.children:
      yield from self.tokens(child, end)

  def flat(self, nodes: list[Node], cuts: Sequence[SourceSpan] = ()) -> str:
    """
    The text of nodes on one line, without the tokens in the spans cuts: comments and whitespace
    become single spaces.  For text that is moved elsewhere, where it must not take up lines.
    """
    out: list[str] = []
    pos = None
    for tok in (t for n in nodes for t in self.tokens(n)):
      s, e = tok.start_byte, tok.end_byte
      if (pos is not None and pos < s and out and out[-1] != ' '
          and not any(cs <= pos and s <= ce for cs, ce in cuts)):
        out.append(' ')
      pos = e
      if not any(cs <= s and e <= ce for cs, ce in cuts):
        out.append(self.src.slice(SourceSpan(s, e)))
    return ''.join(out).strip()

  def compact(self, node: Node, end: int | None = None) -> str:
    """
    The tokens of node (up to offset end) without layout, except a space between two words.  Names
    in this form can be compared.
    """
    out: list[str] = []
    for tok in self.tokens(node, end):
      text = self.text(tok)
      if out and _WORD.match(out[-1][-1]) and _WORD.match(text[0]):
        out.append(' ')
      out.append(text)
    return ''.join(out)

  def analyze(self, node: Node) -> Decl:
    templates = []
    while node.type == 'template_declaration':
      templates.append(node)
      node = node.named_children[-1]

    if node.type == 'fiasco_extension':
      return self.extension(node)
    if node.type in ('type_definition', 'alias_declaration'):
      name = _field(node, 'name') or _declared_type(_field(node, 'declarator'))
      return Decl('typedef', name=self.compact(name)) if name else Decl('code')
    if node.type in _CLASS_TYPES:
      return self.class_decl(node, bool(templates), forward_ok=True)
    if (node.type == 'declaration' and (spec := _field(node, 'type'))
        and spec.type in _CLASS_TYPES and _field(spec, 'body')):
      return self.class_decl(spec, bool(templates))  # struct S {...} s;
    return self.function(templates, node) or Decl('code')

  def class_decl(self, spec: Node, is_template: bool, forward_ok: bool = False) -> Decl:
    name, body = _field(spec, 'name'), _field(spec, 'body')
    if name is None:
      return Decl('code')       # Anonymous: a variable definition
    if body is None:
      if forward_ok and spec.type != 'enum_specifier':
        return Decl('forward', name=self.compact(name))
      return Decl('code')
    return Decl('class', name=self.compact(name), syntax=_CLASS_TYPES[spec.type],
                is_template=is_template,
                has_bases=any(c.type == 'base_class_clause' for c in spec.children),
                brace=body.start_byte, close=body.end_byte - 1)

  def extension(self, node: Node) -> Decl:
    spec = node.named_children[0]
    name, body = _field(spec, 'name'), _field(spec, 'body')
    if name is None or body is None:
      raise Error(self.src.pos(node.start_byte), "malformed EXTENSION")
    bases = next((_span(c) for c in spec.children if c.type == 'base_class_clause'), None)
    return Decl('extension', name=self.compact(name), bases=bases,
                body=SourceSpan(body.start_byte + 1, body.end_byte - 1))

  def function(self, templates: list[Node], node: Node) -> Decl | None:
    """
    Analyze a function definition (or a declaration with '= 0', '= default' or '= delete'); node is
    the node below the template declarations.  Returns None if this is no function definition, else
    a Decl with:

    specs        The specifiers in front of the type, see specifiers().
    name, name_start
                 The unqualified name, and the offset of the qualified name.
    cls, class_targs, func_targs
                 The class and its template arguments (A<T>::f), the template arguments of the
                 function (f<int>).
    args         The span from the parameter list up to the body.
    virt_specs   The spans of override and final.
    default_args The spans of the default arguments.
    assign       '0', 'default', 'delete' or None.
    signature    Tells overloads apart, see signature().
    """
    decl_node = _field(node, 'body') if node.type == 'linkage_specification' else node
    if decl_node is None or decl_node.type not in ('function_definition', 'declaration'):
      return None

    declarator = _field(decl_node, 'declarator')
    fdecl = _function_declarator(declarator)
    params = _field(fdecl, 'parameters')
    post, assign = self.body_start(decl_node, declarator)
    if fdecl is None or params is None or post is None:
      return None
    # The qualified name; a conversion operator has no function declarator.
    qname = _field(fdecl, 'declarator') if fdecl.type == 'function_declarator' else declarator
    name = _unqualified_name(qname)
    if qname is None or name is None or name.type not in _NAMES:
      return None               # E.g. a variable of function pointer type

    targs = _field(name, 'arguments') if name.type == 'template_function' else None
    name_end = targs.start_byte if targs else params.start_byte
    cls, class_targs = self.class_name(qname)
    head_nodes = templates + ([node, decl_node] if decl_node is not node else [node])
    return Decl(
      'function',
      specs=self.specifiers(head_nodes),
      name=self.compact(name, name_end),
      name_start=qname.start_byte,
      cls=cls,
      class_targs=class_targs,
      func_targs=self.compact(targs) if targs else '',
      args=SourceSpan(params.start_byte,
                      max(t.end_byte for t in self.tokens(decl_node, post.start_byte))),
      virt_specs=[_span(c) for c in fdecl.children if c.type == 'virtual_specifier'],
      default_args=self.default_args(params),
      assign=assign,
      signature=self.signature(fdecl))

  def body_start(self, node: Node, declarator: Node | None) -> tuple[Node | None, str | None]:
    """
    Find what follows the function head: ctor initializers or the body, or '= 0', '= default' and
    '= delete'.  Returns that node (or the '=') and the assigned value, or (None, None) if this is
    no function definition.  Two cases come as declarations: '= 0' after a return type, and a body
    followed by ';' (the outline grammar does not look into brace groups, and like tree-sitter-cpp
    for empty braces, takes "A b {};" for a brace initializer).
    """
    if node.type == 'declaration':
      if (declarator and declarator.type == 'init_declarator'
          and (value := _field(declarator, 'value'))):
        if value.type == 'initializer_list':
          return value, None    # A body followed by ';'
        if self.text(value) == '0':
          return next(c for c in declarator.children if c.type == '='), '0'
      return None, None
    return next(((c, _CLAUSES[c.type]) for c in node.children if c.type in _CLAUSES), (None, None))

  def specifiers(self, nodes: list[Node]) -> list[Spec]:
    """
    The specifiers in front of the type of a function, in source order, as (kind, value, span)
    triples.  The kinds are visibility (PUBLIC, ...), implement (IMPLEMENT, ...), inline_specifier
    (NOEXPORT, ALWAYS_INLINE), keyword (inline, static, ...), needs, attribute, template (value:
    text for the declaration and for the definition) and requires.  The sequence ends at the first
    other node, like in the Perl version.  nodes are the template declarations, the linkage
    specification and the function definition.
    """
    specs: list[Spec] = []
    template: Node | None = None
    for node in nodes:
      for i, child in enumerate(node.children):
        if (node.field_name_for_child(i) in ('type', 'declarator', 'body')
            or child.type in ('template_declaration', 'function_definition', 'declaration')):
          break
        if child.type == 'template':
          template = child
        elif child.type != 'comment':
          if (spec := self.specifier(child, template)) is None:
            return specs
          specs.append(spec)
    return specs

  def specifier(self, node: Node, template: Node | None) -> Spec | None:
    """
    Classify a node in front of the function type: returns a specs entry, or None for a node that
    ends the specifiers.  template is the last 'template' keyword, in front of a parameter list.
    """
    if node.type == 'template_parameter_list':
      assert template is not None
      head = [template, node]
      return ('template', (self.flat(head), self.flat(head, self.default_args(node))),
              SourceSpan(template.start_byte, node.end_byte))
    if node.type == 'fiasco_needs':
      return ('needs', [self.compact(c) for c in node.named_children if c.type != 'comment'],
              _span(node))
    if node.type in _FLAT_SPECIFIERS:
      return (_FLAT_SPECIFIERS[node.type], self.flat([node]), _span(node))
    if node.type in _FPP_SPECIFIERS:
      return (_FPP_SPECIFIERS[node.type], self.text(node), _span(node))
    if (text := self.text(node)) in _KEYWORDS:
      return ('keyword', text, _span(node))
    return None

  def default_args(self, params: Node) -> list[SourceSpan]:
    """The spans of the default arguments ('= value') in a parameter list."""
    cuts = []
    for p in params.named_children:
      if p.type == 'template_template_parameter_declaration':
        p = p.named_children[-1]  # template<...> class NAME = DEFAULT
      if eq := next((c for c in p.children if c.type == '='), None):
        cuts.append(SourceSpan(eq.start_byte, p.end_byte))
    return cuts

  def class_name(self, qname: Node) -> tuple[str, str]:
    """
    The class of the qualified function name qname (A<T>::B<U>::f), with the template arguments of
    all but the last component (A<T>::B), and the template arguments of the last component (<U>).
    """
    parts = []
    node: Node | None = qname
    while node and node.type == 'qualified_identifier':
      if scope := _field(node, 'scope'):
        targs = _field(scope, 'arguments')
        parts.append((self.compact(_field(scope, 'name') or scope),
                      self.compact(targs) if targs else ''))
      node = _field(node, 'name')
    if not parts:
      return '', ''
    return '::'.join([n + a for n, a in parts[:-1]] + [parts[-1][0]]), parts[-1][1]

  # Signatures: tell overloads apart (for IMPLEMENT_DEFAULT)

  def signature(self, fdecl: Node) -> str:
    """
    The parameter types and the cv- and ref-qualifiers of a function, in a canonical form: without
    parameter names, default arguments and top-level cv-qualifiers, with sorted cv-qualifiers.
    """
    params = _field(fdecl, 'parameters')
    assert params is not None
    sig = [self.param_signature(p) for p in params.named_children if p.type != 'comment']
    quals = [self.text(c) for c in fdecl.children if c.type in ('type_qualifier', 'ref_qualifier')]
    # "(types)qualifiers", where "(void)" has no parameters
    return f"({','.join([] if sig == ['void'] else sig)}){' '.join(quals)}"

  def param_signature(self, param: Node) -> str:
    type_text = self.compact(_field(param, 'type') or param)
    abstract = _TRAILING_CV.sub('', self.abstract(_field(param, 'declarator')))
    if not abstract:
      return type_text            # Top-level cv-qualifiers do not count
    quals = sorted(self.text(c) for c in param.children if c.type == 'type_qualifier')
    return ' '.join(quals + [type_text]) + abstract

  def abstract(self, node: Node | None) -> str:
    """A declarator without the declared name, e.g. '*const' for '*const p'."""
    if node is None or node.type in ('identifier', 'field_identifier', 'qualified_identifier'):
      return ''
    kind = node.type.removeprefix('abstract_')
    inner = self.abstract(_field(node, 'declarator'))
    if kind == 'pointer_declarator':
      quals = ''.join(sorted(self.text(c) for c in node.children if c.type == 'type_qualifier'))
      return '*' + quals + inner
    if kind == 'reference_declarator':
      target = node.named_children[-1] if node.named_children else None
      return node.children[0].type + self.abstract(target)
    if kind == 'array_declarator':
      size = _field(node, 'size')
      return f"{inner}[{self.compact(size) if size else ''}]"
    if kind == 'function_declarator':
      return inner + self.signature(node)
    if kind == 'parenthesized_declarator':
      return f"({self.abstract(node.named_children[0])})"
    return self.compact(node)


def declaration(src: Source, nodes: list[Node]) -> Decl:
  """
  Analyze a declaration, given as the top-level nodes of its block (none or several are code).  A
  declaration with FPP keywords must be a function (or a class or an EXTENSION).
  """
  a = _Analyzer(src)
  d = a.analyze(nodes[0]) if len(nodes) == 1 else Decl('code')
  if d.kind == 'code':
    keyword = next((n for node in nodes for n in _leaves(node) if n.type in _FPP_KEYWORDS
                    or n.type == 'identifier' and a.text(n) in _FPP_KEYWORDS), None)
    if keyword is not None:
      raise Error(src.pos(keyword.start_byte), "cannot parse this declaration")
  return d
