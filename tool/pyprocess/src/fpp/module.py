"""
The parsed module: chunks of source code in INTERFACE and IMPLEMENTATION sections, and the classes,
functions and includes they define.
"""

from dataclasses import InitVar, dataclass, field
from typing import TypeAlias, TypeVar

from . import Pos
from .source import Source


@dataclass(eq=False, slots=True, kw_only=True)
class Chunk:
  """
  A piece of the input that is output as a unit.  A chunk starts at the beginning of a line, after
  the previous chunk, so it includes the blank lines and comments in front of its code.

  Chunks compare by identity (eq=False): they are keys of the ordered sets of the output generator.
  """
  src: Source
  start: int
  section: str
  part: str                     # Tag of the section ([...] after its name)
  part_ext: str                 # Selects the implementation file
  code_start: InitVar[int]      # Offset of the first line of code
  line: int = field(init=False)
  diag_pos: Pos = field(init=False)  # First line of code, for diagnostics
  printed: bool = field(default=False, init=False)

  def __post_init__(self, code_start: int) -> None:
    self.line = self.src.line(self.start)
    self.diag_pos = self.src.pos(code_start)

  @property
  def file(self) -> str:
    return self.src.path

  @property
  def in_interface(self) -> bool:
    return self.section == 'INTERFACE'


@dataclass(eq=False, slots=True)
class Code(Chunk):
  """Code that preprocess copies without looking into it."""
  text: str


@dataclass(eq=False, slots=True)
class Include(Code):
  """An #include directive."""
  name: str                     # "file.h" or <file.h>, as in NEEDS[]
  needed_inline: bool = False   # Needed by an exported inline function


@dataclass(eq=False, slots=True)
class ClassDef(Chunk):
  """
  A class (struct, union, enum) definition, a forward declaration or a typedef.  Member functions
  are declared in a class or struct when it is printed: the text is split in front of the closing
  brace.
  """
  name: str
  syntax: str                   # class, struct, union, enum, typedef, forward
  text: str = ''                # For all but class, struct and union
  brace: int | None = None      # Offset of the opening brace
  head: str = ''                # Up to the opening brace
  bases_cont: str = ''          # #line after bases added by EXTENSIONs
  body: str = ''                # Opening brace up to the closing brace
  tail: str = ''                # Closing brace up to the end
  has_bases: bool = False
  is_template: bool = False
  nested: bool = False          # Nested class known only from members
  funcs: list['Function'] = field(default_factory=list)

  @property
  def expands(self) -> bool:
    return self.syntax in ('class', 'struct', 'union') and not self.nested


@dataclass(eq=False, slots=True)
class Function(Chunk):
  """
  A function definition.  The head is kept in pieces, so that preprocess can build both the
  declaration inside the class and the definition:

    pretext name args virt_spec posttext

  pretext is the source text in front of the (qualified) name, without the specifiers preprocess
  handles itself (they are kept in attributes); args runs from the parameter list to the body or
  ctor initializer list.
  """
  name: str = ''
  cls: str = ''                 # Class name for member functions
  class_targs: str = ''         # Template args of the class: A<T>::f
  func_targs: str = ''          # Template args of the function: f<int>
  pretext: str = ''
  args: str = ''                # For declarations, with default arguments
  args_def: str = ''            # For the definition
  virt_spec: str = ''           # override, final
  assign: str | None = None     # 0, default or delete
  posttext: str = ''

  visibility: str = 'free'      # public, protected, private, free, static, implementation_only
  default_impl: bool = False    # IMPLEMENT_DEFAULT
  override_impl: bool = False   # IMPLEMENT_OVERRIDE
  overrides_default: 'Function | None' = None
  inline: bool = False          # Output as inline function
  always_inline: bool = False
  constexpr: bool = False
  static: bool = False
  hide: bool = False            # Not exported: NOEXPORT, static
  virtual: bool = False
  explicit: bool = False
  attributes: list[str] = field(default_factory=list)
  requires: str = ''
  class_template: tuple[str, str] | None = None  # (declaration, definition) text
  func_template: tuple[str, str] | None = None  # (declaration, definition) text
  full_specialization: bool = False
  needs: list[str] = field(default_factory=list)

  @property
  def is_member(self) -> bool:
    return self.cls != ''

  @property
  def full_name(self) -> str:
    return self.cls + '::' + self.name if self.cls else self.name

  @property
  def is_template(self) -> bool:
    return self.class_template is not None or self.func_template is not None

  @property
  def is_generic_template(self) -> bool:
    """A template that is not fully specialized: it goes to a header."""
    return self.is_template and not self.full_specialization


# The chunks in the sections of a module (an Include is Code, too)
SectionChunk: TypeAlias = Code | ClassDef | Function
_Chunk = TypeVar('_Chunk', bound=SectionChunk)


@dataclass(eq=False, slots=True)
class Module:
  """All chunks of the input files, and indexes for looking things up."""
  interface: list[SectionChunk] = field(default_factory=list)
  implementation: list[SectionChunk] = field(default_factory=list)
  classes: dict[str, ClassDef] = field(default_factory=dict)
  free_funcs: list[Function] = field(default_factory=list)  # Functions that are not members
  functions: dict[str, Function] = field(default_factory=dict)  # Name and signature -> Function
  includes: dict[str, Include] = field(default_factory=dict)
  impl_parts: dict[str, bool] = field(default_factory=dict)
                                # Ordered set of implementation file parts

  def add(self, chunk: _Chunk) -> _Chunk:
    (self.interface if chunk.in_interface else self.implementation).append(chunk)
    return chunk

  def funcs_of(self, cls: str) -> list[Function]:
    """Member functions of class cls, or free functions for cls ''."""
    if not cls:
      return self.free_funcs
    return self.classes[cls].funcs if cls in self.classes else []
