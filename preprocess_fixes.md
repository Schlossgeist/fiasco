# `tool/preprocess/src/preprocess` — bugs, inconsistencies and edge cases

Line numbers refer to `tool/preprocess/src/preprocess` at commit `07ea18e1`.
Entries marked **[verified]** were reproduced with a small input file; the
others were found by reading the code.

Fiasco's build calls the tool as `preprocess [-i] -t -p auto/new_ -e "<parts>" -s -h <hdr> -c <base> <files>`,
so `-s` and `-e` are always set. Entries that apply only to other option
combinations are marked as such.

**Tests:** Most entries have a regression test `tool/preprocess/test/bug_*.cpp`
(listed in `BUG_TESTS`, run with `make -k test-bugs`). `verify/` holds the
output the *fixed* tool should produce, so these tests fail until the bug is
fixed; then move the test to `TOOL_TESTS`. The expected error messages for B4
and C4 are proposals. Entries without a test: B8, C5, C7, E3–E6 and E9.
Their fix is either a design decision or not observable in the output.

---

## A. Silent miscompilation / lost code (high severity)

### A1. A URL (or any `//`) inside a `/* */` comment can silently drop the rest of the file **[verified] [FIXED]**
> Fixed with the single-pass lexer `stash_comments_and_literals()`. Test:
> `comment_url`.

```cpp
/* see http://example.com */
PUBLIC void A::f() {}
/* end */
```
`A::f` and everything up to the next `*/` disappear from the output with no
error. If there is no later `*/`, everything up to the end of the file is lost.
- **Cause:** `read_more()` (l. 1143) replaces `//…\n` comments before
  `/*…*/` comments (l. 1149). The `//example.com */` text, including the `*/`,
  becomes a line comment. The `/*` then looks unterminated, so `read_more` keeps
  reading lines until another `*/` appears. The greedy `/\*.*\*/` then turns the
  whole range into one "comment".
- **Fix:** Replace the separate regex passes with one left-to-right lexer that
  recognises whichever of `//`, `/*`, `"`, `'` comes first, and skips to its
  matching end. Also see A2.

### A2. The block-comment regex is greedy and hides code between two comments **[verified] [FIXED]**
> Fixed together with A1 (non-greedy match in the lexer). Test:
> `comment_greedy`.

`PUBLIC /* a */ void A::f() /* b */ {}` is stored as `PUBLIC <comment> {}`. The
function is not recognised, `A::f` is never declared in the class, and the
output contains a literal `PUBLIC` keyword.
- **Cause:** `s|(/\*.*\*/)|…|s` (l. 1149) uses greedy `.*`.
- **Fix:** Use `/\*.*?\*/` (or the lexer from A1).

### A3. Preprocessor directives inside `#if 0` are still emitted **[verified] [FIXED]**
> `handle_preproc` now drops every directive inside an ignored branch. Test:
> `if0_directives`.

```cpp
#if 0
#error never
#include "dead.h"
#define DEAD 1
#endif
```
All three directives appear in the output. `#include` is even hoisted to the top
of the header.
- **Cause:** `handle_preproc()` (l. 1180–1224) checks `ignoring()` only for
  nested `#if/#else/#endif`. The `#include` branch and the fallback
  `handle_source_code()` run without checking it. The `ignoring()` check in
  `parse_file` (l. 789) comes after the preprocessor branch.
- **Fix:** At the start of `handle_preproc`, after updating the if-stack, add
  `return if ignoring();`. Do the same for the `#include` branch.

### A4. `#elif` after `#if 0` makes the branch unconditional and emits a stray `#else` **[verified] [FIXED]**
> `#elif X` directly after an `#if 0` branch is emitted as `#if X`, and the
> rest of the conditional is passed through as code. `#elif 0` keeps
> ignoring. Test: `if0_elif`.

```cpp
#if 0
int a;
#elif defined(FOO)
int b;
#else
int c;
#endif
```
produces `int b;` followed by a lone `#else`, which fails to compile.
- **Cause:** `#elif` flips the state from 1 to -1 and is dropped, because the
  state before it was "ignoring". The later `#else` flips -1 back to 1, but
  `$ignoring` was false, so the `#else` line is emitted as code.
- **Fix:** When the top entry is an `#if 0` (`value == 1`) and the directive is
  `#elif X`, rewrite it to `#if X` and replace the stack entry with a normal
  "pass-through" entry (`value => 0`). Then the following `#else` and `#endif`
  are emitted as code.

### A5. A nested `#if(` without whitespace inside `#if 0` ends the dead block too early **[verified] [FIXED]**
> Directive names are now matched with `\b`, and `#if (0)` is recognised
> like `#if 0`. Test: `if0_nested_paren`.

`#if 0` / `#if(1)` / `#endif` / `int dead;` / `#endif` emits `#if(1)`,
`int dead;` and a stray `#endif`.
- **Cause:** The regex `/^$s\#\s*if(def|ndef)?\s/` (l. 1193) requires whitespace
  after `if`.
- **Fix:** Use `/^$s\#\s*if(?:n?def)?\b/`. The `#if 0` detection (l. 1187)
  should also accept forms like `#if (0)`.

### A6. Overloads collide with IMPLEMENT_DEFAULT / IMPLEMENT_OVERRIDE **[verified] [FIXED]**
> `%functions` is now keyed by `function_key()`: the full name plus the
> parameter types (`normalize_list(..., 'signature')`) with comments, default arguments and parameter names
> removed, cv-qualifiers in canonical order (`const T` = `T const`,
> `volatile const` = `const volatile`), top-level cv-qualifiers dropped, and
> the cv/ref qualifiers after `)` kept. Typedefs are not resolved; such a
> mismatch fails loudly (redefinition, or "No default implementation").
> Test: `default_overload`.

```cpp
IMPLEMENT_DEFAULT void A::f(int) {}
IMPLEMENT         void A::f(long) {}
```
`A::f(int)` is silently not emitted (`printed = 1`), and the tool prints a
warning saying `f(long)` "overrides an IMPLEMENT_DEFAULT function".
- **Cause:** `%functions` is keyed only by `full_name` (`Class::name`, l. 1509).
- **Fix:** Key by name plus a normalised parameter list. Strip whitespace,
  comments, parameter names and default arguments. The `cv`/ref qualifiers
  after `)` must stay in the key.

### A7. Function templates marked `IMPLEMENT` / `IMPLEMENT_DEFAULT` are never emitted **[verified] [FIXED]**
> The public-template filter now also accepts non-member functions with
> visibility `implementation_only`. Test: `implement_template_free`.

`IMPLEMENT template<typename T> void g(T) {}` (free function) does not appear in
any output file, and there is no diagnostic.
- **Cause:** Such functions get `visibility = 'implementation_only'`. The public
  template list (l. 305) requires `visibility eq "free"`. The private list
  (l. 410) requires `'static'` or a member. The `.cc` loop skips all
  non-specialised templates (l. 480).
- **Fix:** In the public-template filter (l. 310), treat a non-member
  `implementation_only` function like `free`.

### A8. Trailing-return types, trailing `requires` and some conversion operators are not parsed **[verified]**
- `PUBLIC auto A::g() -> decltype(x) {…}` and
  `PUBLIC template<int N> void A::f() requires (N > 0) {}` fail with the
  misleading error "only one visibility attribute allowed".
- `PUBLIC A::operator char const *() const {…}` is not recognised at all and is
  emitted as raw code, including `PUBLIC`.
- **Cause:** The name regex (l. 1007) takes the *last* parenthesised group as the
  argument list, so `decltype(...)` or `requires (...)` is taken as the function
  name. `$operator_name` (l. 600) accepts only a single identifier after
  `operator`, not a type like `char const *`.
- **Fix:** Before matching the name, remove `-> …` and `requires …` from the end
  of `pretext` and keep them as specifiers, like `noexcept`. Extend
  `$operator_name` to accept a type-id (identifiers, `::`, template args,
  `const`, `volatile`, `*`, `&`) followed by `(`.

### A9. Brace initialisers in constructor init lists break the generated declaration **[verified] [FIXED]**
> The new `function_body_start()` finds the body `{` with a token scanner: it
> skips braces inside `()`/`[]` and brace initializers after a ctor-initializer
> `:` (a `:` that follows `)`, `]` or `noexcept`). If a chunk ends inside an
> initializer list, the block reader keeps reading. `$member_initializer`
> now accepts qualified names, `{…}` and `...`. Tests: `ctor_brace_init`,
> `ctor_qualified_init`.

`PUBLIC A::A(int x) : a{x} {}` produces `A(int x) : a;` in the class body.
- **Cause:** The function regex (l. 963) splits at the first `{`, so
  `pretext` = `… : a`. `$ctor_initializer` (l. 630–631) accepts only `( … )`, so
  the `: a` remainder becomes part of `args`. Qualified base initialisers
  (`: ns::Base(x)`) and pack expansions (`Base(args)...`) also fail, for the
  same reason.
- **Fix:** Find the body `{` by bracket matching after the argument list, not by
  "first `{`". Allow `{…}` and qualified names in `$member_initializer`.

### A10. Default arguments with commas or braces are mangled in definitions **[verified] [MOSTLY FIXED]**
> Commas: fixed. Default (template) arguments are now removed by
> `normalize_list(..., 'definition')`, which splits with the bracket-depth
> scanner `split_top_level()` (the same code computes the A6 key). Test:
> `default_arg_commas`. Braces: fixed together with A9; the body is now found
> by `function_body_start()`, which skips braces inside `()`. Test:
> `default_arg_braces`. Still open: a `>` inside parentheses in a template
> parameter list (`int N = (3 > 2)`), which `$tparen_group` cuts off before
> the defaults are removed.

- `void A::k(Foo<int, int> x = Foo<int, int>())` → the definition becomes
  `void A::k(Foo<int, int> x, int>())`.
- `void A::f(int b = {})` → not recognised as a function, because `{` ends
  `pretext`.
- **Cause:** The removal regex `$expr = [^(),]* (?:$paren_group)? [^(),]*`
  (l. 1926) does not understand `<…>`, more than one paren group, or `{…}`.
  The same applies to default template arguments (l. 1897, l. 1913):
  `typename = decltype(f(a, b))`.
- **Fix:** Split the argument list at top-level commas with a bracket-depth
  scanner that tracks `()`, `[]`, `{}` and `<>`. Then drop everything after a
  top-level `=` in each parameter.

### A11. `>=` / `<=` inside `noexcept(...)` or other specifiers is treated as a default argument **[verified] [FIXED]**
> Default arguments are now removed only from the parameter list itself, and
> `split_top_level()` treats `==`, `!=`, `<=` and `>=` as operators. Test:
> `noexcept_ge`.

`noexcept(sizeof(int) >= 4)` becomes `noexcept(sizeof(int) >)` in the definition.
- **Cause:** The look-behind `(?<![=!])` (l. 1927) does not exclude `<` and `>`.
  `$func_specifiers` (noexcept, attributes) is appended to `args` (l. 1016), so
  the default-argument removal also runs on it.
- **Fix:** Use `(?<![=!<>])=(?!=)`. Also keep `func_specifiers` separate from
  `args`, so the removal only runs on the parameter list.

### A12. EXTENSION base classes are silently not added when the class head contains regex metacharacters **[verified] [FIXED]**
> The inheritance specifiers are now inserted with `substr` after the
> class-head prefix, so no regex is involved. Test: `extension_regex_meta`.

`template<typename T> class alignas(8) A : public Foo<T*>` plus
`EXTENSION class A : public B {…};`: base `B` is not added, and there is no
diagnostic.
- **Cause:** `$$txt =~ s/^$pre/…/s` (l. 930, 935) interpolates `$pre` as a regex.
  Characters such as `(`, `*`, `[`, `+`, `?` change its meaning.
- **Fix:** Use `s/^\Q$pre\E/…/s`, or `substr`, because `$pre` is a prefix by
  construction.

### A13. EXTENSION adds `,Base` instead of `: Base` when the class head contains `::` **[verified] [FIXED]**
> The new `has_base_clause()` ignores `#line` lines and bracketed groups
> (`()`, `[]`, `<>`), then looks for a `:` that is not part of `::`. Test:
> `extension_scope_colon`.

`template<typename T = N::X> class A` + `EXTENSION class A : public B` →
`class A , public B`.
- **Cause:** `/^.*:(?!:)(.*)$/` (l. 928) matches the second `:` of `::`.
- **Fix:** Use `(?<!:):(?!:)`. Better, look for a top-level `:` that follows the
  class name and is not inside `<…>`, `(…)` or `[[…]]`.

### A14. A cyclic NEEDS chain that does not include the root function hangs the tool **[verified]**
`f NEEDS g`, `g NEEDS h`, `h NEEDS g` → endless loop with growing memory use;
it timed out in testing.
- **Cause:** `handle_inline` (l. 2089–2117) only checks for cycles that lead back
  to `$function` (`$i == $function`).
- **Fix:** Track a set of objects currently "in progress" on the work stack. If an
  object is pushed while it is still in that set, report the cycle.

### A15. Overloaded inline functions are ignored as transitive NEEDS **[verified]**
`lookup_by_name()` returns a list (`return @grepresult`, l. 2007). At l. 2082
(`my $o = lookup_by_name(...)`) it is called in scalar context. For two or more
overloads it returns the *count*, and `next if ! ref $o` skips the dependency
without any message. The same happens at l. 2104. A public inline function
reached this way can end up with a private inline dependency that is only defined
in `_i.h`.
- **Fix:** Call it in list context: `push @moreneeded, grep { ref } lookup_by_name(...)`.

### A16. Conditional `#include`s are moved out of their `#if` **[verified]**
```cpp
INTERFACE:
#ifdef CONFIG_X
#include "x.h"
#endif
```
The header contains `#include "x.h"` unconditionally at the top, and an empty
`#ifdef CONFIG_X` / `#endif` further down.
- **Cause:** All `include` chunks are printed first (l. 268, 334, 375). The
  surrounding `#if`/`#endif` are ordinary code chunks. The TODO file lists
  top-level conditional compilation as unsupported, but nothing warns about it.
- **Fix:** Track the depth of all `#if*` directives, not only `#if 0`. If an
  `#include` appears at depth > 0, keep it in place as a code chunk, or at least
  emit a warning or error.

---

## B. Multi-file / section handling

### B1. The first block of every input file after the first gets the previous file's position and part **[verified] [FIXED]**
> `read_more()` now stops at the end of each file. `parse_file()` calls the new
> `end_of_file()`, which runs the end-of-file checks and opens the next file
> with `open_next_file()`, so every file starts a fresh block with its own
> position and part. This also fixes the first file: its leading comment got
> part `''` and was dropped with `-s`. Trailing whitespace and comments at the
> end of a file are dropped for every file (before: only the last one; the
> others were moved into the next file). Test: `multifile_pos`.

With `-s mf-a.cpp mf-b.cpp`, the leading comment of `mf-b.cpp` goes into
`mf-a.cc` with `#line 5 "../mf-a.cpp"`.
- **Cause:** `parse_file` computes `$block_pos = $src_pos + 1` (l. 688) *before*
  `read_more()` switches to the next file (l. 1074–1098). `part_ext`,
  `file` and `line` are therefore taken from the old file.
- **Fix:** Make `read_more` return "end of file" at each file boundary. Then
  `parse_file` loops over the files and resets `$block_pos` for each one, or
  recomputes `$block_pos` after the file is opened.

### B2. An unterminated block in one file silently continues into the next file **[verified] [FIXED]**
> `end_of_file()` reports "Unexpected end of file in block" (and open `#if`s)
> at every file boundary. Test: `unterminated_block`.

`void f() {` at the end of `un-a.cpp` absorbs `un-b.cpp`, including its
`IMPLEMENTATION:` marker, as part of the function body. Exit status is 0.
- **Cause:** Same as B1. The check "Unexpected end of file in block" (l. 1060)
  only runs after the *last* file.
- **Fix:** Same restructuring as B1. Run the unfinished-block check at every file
  boundary.

### B3. Section tags keep trailing whitespace, which ends up in output file names **[verified]**
`IMPLEMENTATION [ foo ]:` without `-s` creates `out-foo .cc`. With `-h`,
`INTERFACE [ x ]:` compares `"x "` against `-h x` and reports a false
inconsistency (l. 740).
- **Cause:** `([A-Za-z0-9_,\{\}!\s&|\(\)-]+)` (l. 714) is greedy and includes
  `\s`, so the following `$s` matches nothing.
- **Fix:** Trim `$3` (`s/^\s+|\s+$//g`) before using it.

### B4. Juxtaposed tags are accepted and behave inconsistently **[verified]**
With `-e a`: `[a b]` evaluates `"10"`, which is true, so it acts like OR.
`[!a b]` evaluates `"!01"`, which is false (`!(a b)`). `[a !b]` evaluates
`"1!0"`, which is a syntax error.
- **Cause:** `match_e_opt` (l. 652–659) concatenates the mapped tokens and calls
  `eval` on the result, without checking that operators and operands alternate.
- **Fix:** Reject two operands in a row (or two binary operators in a row) with a
  clear error. Better, write a small recursive-descent evaluator instead of
  `eval`.

### B5. `match_e_opt` reports the wrong text on syntax errors **[verified]**
The error message is `syntax error in tag ''`.
- **Cause:** It prints `$tag` (l. 663), which the tokenizer loop has already
  consumed down to an empty string.
- **Fix:** Print `$orig_tag`. Also include `$@` from the `eval`.

### B6. Section markers, `//-` and `// preprocess off` are processed inside `#if 0` **[code inspection]**
These checks (l. 700–775) run before `ignoring()` (l. 789). A section marker
inside `#if 0` triggers `check_empty_ifstack()` and a "missing endif" error. A
`// preprocess off … on` region inside `#if 0` is emitted verbatim.
`TAG_ENABLED(...)` is evaluated in dead code too, and can abort on syntax errors.
- **Fix:** Check `ignoring()` before any of these. Section markers inside `#if 0`
  should be an explicit error.

### B7. `-e` without `-s` creates `.cc` files for disabled parts and for INTERFACE tags *(not used by Fiasco)* **[code inspection]**
`$impl_parts{$current_part} = 1` (l. 725) runs before `match_e_opt`. It also runs
for INTERFACE sections when `-e` is set (l. 720). Disabled sections and tagged
INTERFACE sections therefore produce empty files named after the tag
*expression*, for example `base-a,!b.cc`.
- **Fix:** Register the part only when the section is enabled and is an
  IMPLEMENTATION section.

### B8. `-o` and `-h` disagree on the public header name *(not used by Fiasco)* **[code inspection]**
With `-o`, the header is written to `${opt_o}.h` (l. 155), but `_i.h` and `.cc`
`#include "${public_base}.h"` (from `-h` or `INTERFACE[name]`). The `.cc` file
also includes `${incfile_base}_i.h` (from `-c`), while `_i.h` is written as
`${outfile_base}_i.h`.
- **Fix:** Derive the written file names and the `#include` names from the same
  variables, and document how `-o`, `-p`, `-h` and `-c` combine.

---

## C. Parsing limitations that produce wrong output instead of an error

### C1. A class whose `;` is on the next line is split between `_i.h` and `.cc` **[verified]**
`struct S { int a; }` followed by `;` on its own line puts the struct in `_i.h`
without the `;`, and the lone `;` in `.cc`. The result does not compile. This also
affects `}` followed by `__attribute__((packed));` on the next line.
- **Cause:** Block detection (l. 793–807) considers the chunk complete as soon as
  the braces balance.
- **Fix:** For `struct/class/enum/union` definitions, keep reading after the
  closing `}` until a `;` is found.

### C2. `enum class`, `using X = …` and `union` are not registered as types **[code inspection]**
For `enum class Foo {…}`, the classdef regex (l. 821) takes `class` as the name
and fails, so the definition becomes a plain code chunk. Alias declarations and
unions are also never registered. `NEEDS[Foo]` then fails with "Cannot find",
and these types cannot be pulled into the inline output.
- **Fix:** Allow an optional `(?:class|struct)` after `enum`, add `union`, and
  register `using Name =` the same way as `typedef`.

### C3. `inline` is stripped from all of the class body without `-i` **[verified]**
`static inline int counter = 0;` becomes `static int counter = 0;`. The
generated code fails to compile (in-class initialiser on a non-const static) or
fails to link.
- **Cause:** `s/\binline\b[ \t]*//g` on the whole class pretext (l. 1811).
- **Fix:** Remove only the `inline` keywords that preprocess itself manages, or
  drop this rewrite entirely. Functions defined in the class body are implicitly
  inline anyway.

### C4. Misleading error message for a visibility keyword in the wrong position **[verified]**
`[[nodiscard]] PUBLIC int A::f()`, `inline PUBLIC …`, `PUBLIC` on a free
function, and every case in A8 report "only one visibility attribute allowed at
start of declaration".
- **Cause:** l. 1493 runs whenever `PUBLIC|PRIVATE|PROTECTED` remains after the
  specifier loop.
- **Fix:** Report what actually happened, for example "visibility specifier must
  come first", "visibility specifier on non-member function", or "could not
  parse function head". Optionally accept attributes before the visibility
  keyword.

### C5. Fake nested classes are always marked as templates **[code inspection]**
`defined $func->{class_templateargs} ? "template" : ""` (l. 1287) is always true,
because `class_templateargs` is initialised to `''` (l. 970). Member templates of
non-template nested classes are then classified as `classtemplate` instead of
`funtemplate` (l. 1358).
- **Fix:** Use `$func->{class_templateargs} ne ''`.

### C6. NEEDS cannot refer to members of nested classes **[verified]**
`NEEDS[O::I::x]` fails with "Cannot find O::I::x".
- **Cause:** `split /::/, $item` (l. 1985) keeps only the first two components.
- **Fix:** Split at the last `::`:
  `my ($classname, $funcname) = $item =~ /^(.*)::(.*)$/`.

### C7. Members of class-template specialisations are added to the primary template **[code inspection]**
For `template<> void Foo<int>::f() {}` or a partial specialisation, the
declaration is pushed into `$classes{Foo}` (l. 1544), so it is declared in the
primary template body.
- **Fix:** Use `class_templateargs` to tell specialisations apart, or require
  `IMPLEMENT` for them and report an error otherwise.

### C8. Raw string literals and `\x`/`\u` character escapes are not lexed **[code inspection] [PARTLY FIXED]**
> The A1 lexer handles arbitrary escape sequences. It also no longer lets
> string or character literals span lines, so an unmatched quote cannot hide
> code on later lines (test: `raw_string`). Raw strings are still not
> recognised: `R"(a"//)"` is lexed as the string `"(a"` followed by a `//`
> comment, and `R"(a"/*)"` as a string followed by an unterminated `/*`
> comment; both abort with "Unexpected end of file in block". Raw strings
> without comment markers, such as `R"(a"b)"`, only come out intact because a
> stray quote cannot span lines. Multi-line raw strings are not supported.

The character regex (l. 1125) does not match `'\x41'` or `'é'`. The string
regex (l. 1132) does not understand `R"delim(…)delim"`. An unmatched quote can
pair with a quote on a later line and hide code from the parser. Quotes inside a
multi-line `/* */` comment can do the same when the comment ends on the same
line as later code.
- **Fix:** Use the lexer from A1, with support for raw strings and arbitrary
  escape sequences.

---

## D. Line-number (`#line`) issues

### D1. Wrong `#line` for function declarations without leading whitespace **[verified] [FIXED]**
> `[\s\n]+` is now `[\s\n]*`. Test: `lineno_decl`.

A free function that starts directly on the line after `IMPLEMENTATION:` gets
`#line 9` instead of `#line 2` for its declaration in the header. The offset is
the function's length.
- **Cause:** `print_lineno_sans_empty_lines` (l. 1623) uses `s/^([\s\n]+).*$/$1/s`.
  With no leading whitespace, the substitution fails and `$start_of_code` keeps
  the *whole* function text.
- **Fix:** Use `[\s\n]*` instead of `+`.

### D2. Removing default arguments or default template arguments shifts the body's line numbers **[verified] [FIXED]**
> `normalize_list(..., 'definition')` and the `override`/`final` removal
> replace the removed text with as many newlines as it spanned, counted by the
> new `count_newlines()` (which includes newlines inside comments). Test:
> `lineno_default_arg`.

For `void A::f(int a =\n  1)`, the definition becomes `void A::f(int a)`, so every
following line of the body is reported one line too early.
- **Cause:** The removals at l. 1913, 1920 and 1927 delete newlines along with the
  text.
- **Fix:** Replace the removed text with the same number of `\n` characters, for
  example
  `s/…/"\n" x (() = $& =~ \/\n\/g)/ge`.

### D3. Errors are reported at the end of the block instead of its start **[verified] [FIXED]**
> Block-level diagnostics now use `$code_pos`, the first line of code in the
> block (after leading whitespace and comments), set by the new `code_pos()`.
> Function and class chunks keep it for diagnostics printed later
> (`Chunk::diag_pos`). A `TAG_ENABLED` syntax error reports the exact line.
> "Unexpected end of file in block" and the `implement_default*` messages now
> point at the code line instead of the blank line before it. Test:
> `error_pos`.

Most `error($src_pos, …)` calls in `handle_function` and `match_e_opt` (l. 1311,
1317, 1371, 1506, 663) use the current read position, which is the *last* line of
the block. Others use `$block_pos`.
- **Fix:** Use `$block_pos` (or the chunk's `pos`) consistently.

---

## E. Robustness / hygiene

### E1. A `//` comment on the last line without a trailing newline causes a spurious error **[verified]**
"Unexpected end of file in block starting here".
- **Cause:** The comment regex (l. 1143) requires `\n`.
- **Fix:** Use `(?:\n|\z)`, or append `"\n"` to a final line that has none.

### E2. `error()` exits immediately, so the error counter and summary are dead code **[code inspection]**
`error()` calls `exit 128` (l. 2180). `$num_errors` and the "found N error(s)"
summary (l. 493–497) are therefore unreachable, and only the first error is ever
reported. Errors raised while writing output (missing default implementation,
"Cannot find", circular NEEDS, hidden dependency) leave partially written files
behind.
- **Fix:** Decide which behaviour is intended. Either keep `exit` and delete the
  dead code, or collect errors and exit at the end. Write outputs to temporary
  files and `rename` them only after success. Fiasco's `new_` prefix and compare
  step reduce the impact, but do not remove it.

### E3. The "Function in INTERFACE section" check is dead code **[code inspection]**
`$src_pos->in_interface` (l. 1504) is always false, because `$src_pos->{section}`
is never set; only `$block_pos` has it. Commit `7e3b3983` deliberately allows
function definitions in INTERFACE. Non-inline, non-template functions defined
there end up in the header without `inline`, which causes ODR / multiple-definition
errors.
- **Fix:** Remove the dead check. If INTERFACE functions are intended, warn
  (or add `inline` automatically) for non-inline, non-template definitions there.

### E4. `Src_pos` operator overloads are wrong but currently unused or harmless **[code inspection]**
In l. 519–524:
- `+` and `-` ignore the right operand and always add or subtract 1.
- `-` ignores the swapped flag.
- `+=` and `-=` return a number, so `$pos += 2` would turn `$pos` into a plain
  integer.
- **Fix:** Implement them properly (`line + $_[1]`, return `$_[0]` from the
  mutators), or remove all of them except `+`.

### E5. `lookup_by_name` autovivifies unblessed `%classes` entries **[code inspection]**
`@{$classes{$classname}->{funcs}}` (l. 1993, 2001) creates `$classes{X} = {}` for
unknown classes. Free functions are also stored under `$classes{''}` (l. 1544).
Later method calls on these entries (`->in_interface`) would crash. Today this
only stays hidden because `error()` exits first.
- **Fix:** Check `exists $classes{$classname}` first. Keep free functions in their
  own list.

### E6. Two-argument `open` on input file names **[code inspection]**
`open(INPUT, $file)` (l. 1082) interprets leading `<`, `>`, `|` and surrounding
whitespace in file names.
- **Fix:** Use `open(my $in, '<', $file)`. Use 3-argument `open` for the outputs as
  well.

### E7. Option handling **[code inspection]**
- The return value of `getopts` is ignored, so unknown options do not stop the run.
- No input file is not an error; the tool writes empty outputs.
- `usage` goes to STDOUT.
- The usage text has typos: "qouted", "includ", "ommitted". The option
  comments have more: "generatung" (l. 57), "extenstion" and "extention"
  (l. 68–69).
- **Fix:** `getopts(...) or do { usage; exit 2 }`, check `@ARGV`, print usage to
  STDERR, and fix the typos.

### E8. Verbose / `-d` output mislabels `TAG_ENABLED` results **[code inspection]**
`TAG_ENABLED(x)` goes through `match_e_opt`. With `-d` it prints
"Drop SECTION: [(x)]" for every false `TAG_ENABLED` expression.
- **Fix:** Pass a context flag to `match_e_opt`, or print the message from the
  section-handling caller instead.

### E9. Bytes `\001`, `\002`, `\003` in the source are misinterpreted **[code inspection]**
These control characters are used as internal placeholder markers (l. 591, 1118,
1125). If one appears literally in the input, the comment-expansion step
(l. 1635) restores the wrong text.
- **Fix:** Reject these bytes in the input, or escape them before parsing.
