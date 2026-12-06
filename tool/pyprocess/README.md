# pyprocess -- A C++ preprocessor (Python rewrite of preprocess)

pyprocess turns Fiasco's unit-style C++ modules (`foo.cpp`) into a public
header (`foo.h`), a private header (`foo_i.h`) and implementation files
(`foo.cc`).  It is a drop-in replacement for `tool/preprocess`: it takes the
same options and generates code that compiles the same.  The language is
described in `../preprocess/README` and `../preprocess/doc/manpage.dox`.

## Requirements

Python 3.10 or newer with the tree-sitter binding and the tree-sitter-fpp
grammar (<https://github.com/Schlossgeist/tree-sitter-fpp>) with its outline
dialect `fpp_outline` (branch `fpp-outline`, `language_fpp_outline()` in
Python):

```sh
pip install tree-sitter git+https://github.com/Schlossgeist/tree-sitter-fpp@fpp-outline
```

(or `pip install <path to a tree-sitter-fpp checkout>`).  To install them into
a venv instead, e.g. `tool/pyprocess/.venv`:

```sh
python3 -m venv tool/pyprocess/.venv
tool/pyprocess/.venv/bin/pip install tree-sitter git+https://github.com/Schlossgeist/tree-sitter-fpp@fpp-outline
```

Run it as `python3 tool/pyprocess/src/pyprocess.py <options> <files>` (or
directly: it is executable).  To build Fiasco with pyprocess, set in the
build directory's `Makeconf.local`:

```make
PREPROCESS = $(srcdir)/../tool/pyprocess/src/pyprocess.py
```

(Fiasco's Makefiles run `$(PREPROCESS)` as a command and also use it as a
prerequisite, so it must be the path of the script itself.)  With

```make
PREPROCESS_BATCH = y
```

the build preprocesses all modules that are out of date in one run of
pyprocess (`--batch`), in parallel with `make -j`.  If the packages are in a
venv,

```make
PREPROCESS_VENV = $(srcdir)/../tool/pyprocess/.venv
```

runs pyprocess with the venv's `python3` instead of the one on the `PATH`.

## How it works

`src/pyprocess.py` is the program (command line options, output files); the
code is in the package `src/fpp` next to it:

- `source.py`: `Source`, the text of an input file.  Everything else works
  with offsets into the original text, so the output keeps all comments and
  the line structure.
- `decl.py`: Parses a file with tree-sitter, splits its top-level items
  (section markers, directives, magic comments, declarations) into blocks of
  whole lines like the Perl version, and analyzes their declarations.
  The outline grammar of tree-sitter-fpp does not look into brace groups
  (function and class bodies, initializers), directives, `#if 0` blocks and
  `// preprocess off` regions, so unexpanded macros and other code
  tree-sitter cannot parse there do not matter.  Fiasco's attribute macros
  in function heads (`FIASCO_INIT`, ...) are blanked for the parser; the
  output still contains them.  See the comment at the top of the file.
- `reader.py`: Reads the blocks of the input files and gives them their
  meaning: sections and tags, `TAG_ENABLED()`, FPP keywords, `EXTENSION`,
  `IMPLEMENT_DEFAULT`.
- `module.py`: The parsed module: chunks (code, includes, classes, functions)
  of the `INTERFACE` and `IMPLEMENTATION` sections.
- `writer.py`: Writes the three kinds of output files, and exports inline
  functions in the order their `NEEDS[]` require.
- `tags.py`: Tag expressions of sections and `TAG_ENABLED()`.
- `batch.py`: Batch mode (`--batch`): many modules in one run, in parallel
  with `-j`.
- `__init__.py`: `Pos` (file and line for messages), the exception `Error`,
  and the logger `log` with the handler `messages`, which counts the warnings.

Warnings go through the `logging` module; errors are `Error` exceptions,
which the program logs.  An error, or a warning with `-W`, stops pyprocess
before it writes any output file (in batch mode, any output file of that
module).

## Differences to the Perl version

pyprocess fixes the bugs listed in `preprocess_fixes.md` in the Fiasco root
directory, except C7 (members of class template specializations) and B8
(`-o` and `-h`).  Some visible consequences:

- Function heads may contain trailing return types, trailing requires
  clauses and conversion operators to any type.
- `enum class`, unions and alias declarations (`using X = ...`) are types for
  `NEEDS[]`; a class whose `;` is on the next line stays in one piece.
- Like typedefs, these types move from an `IMPLEMENTATION` section to the
  private header, so they can only use names that the headers declare, not
  the constants or variables of the `.cc` file.
- Overloaded inline functions in `NEEDS[]` are all exported; cycles in
  `NEEDS[]` are reported instead of hanging.  `-w` reports a `NEEDS[]` entry
  without inline code once, not every time it is looked up.
- Declarations with FPP keywords that cannot be parsed are an error (the Perl
  version copied them to the output, keywords included).  So are visibility
  keywords on non-member functions and visibility keywords that do not come
  first.
- Without `-i`, `inline` is removed only from member function declarations
  in class bodies, not from inline variables.
- `#if 0` blocks are copied to the output like other conditionals, instead of
  being dropped.  A section marker inside a conditional is an error, and an
  `#include` inside one stays in place.
- The uppercase spelling `INLINE` is no longer recognized.
- `#line` directives are correct for multi-line `NEEDS[]` and moved template
  heads; the whitespace of the output differs in places.
- A declaration ends where tree-sitter says it does, not at the end of the
  first line where its braces are balanced: e.g. a `static_assert()` with
  brace initializers over several lines stays in one piece.

## Tests

- `make -C test test`: Run the tests; `verify/` holds the expected output.
- `make -C test init`: Recreate `verify/` from the current output.
- `make -C test test-batch`: Run some of the tests in one batch.
- `make -C test parity PARITY_BUILDS="<build dirs>"`: Run the Perl preprocess
  and pyprocess on all modules of Fiasco build directories and compare the
  results.

They run pyprocess and the test scripts with the `python3` of
`PREPROCESS_VENV` if it is set (relative to `test/`, e.g.
`make -C test test PREPROCESS_VENV=../.venv`).

`test/fppdiff.py` compares generated files as the compiler sees them: as
token sequences without comments and whitespace (and, with `-l`, the source
position of each token according to the `#line` directives).  It has a
C++ tokenizer of its own.
