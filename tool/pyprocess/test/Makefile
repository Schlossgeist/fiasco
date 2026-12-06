# scan the L4 global configuration file
L4DIR	?= ../../..
#include $(L4DIR)/mk/Makeconf

-include Makeconf.local

# The Python venv with the packages of pyprocess, relative to this directory.
# Empty: the python3 on the PATH.
PREPROCESS_VENV ?=
PYTHON3 ?= $(if $(PREPROCESS_VENV),$(PREPROCESS_VENV)/bin/python3,python3)
TOOL = ../src/pyprocess.py
TOOL_DEPS = $(TOOL) $(wildcard ../src/fpp/*.py)
# Guard against the tool hanging
TOOL_RUN = timeout 10 $(PYTHON3) $(TOOL)

all:: test

# A failed tool run must not leave an up-to-date target behind, or the test
# would pass on the next run.
.DELETE_ON_ERROR:

ALL_TESTS = $(TOOL_TESTS)
TOOL_TESTS = mapping mapping_inline random random_inline extern_c static \
  noinline explicit operator template template_inline c-preproc \
  if0_directives if0_elif if0_nested_paren if0_preprocess_off \
  if0_missing_endif cond_section_marker \
  inline inline_noinline \
  parser parser_noinline \
  comment_in_string comment_url comment_greedy \
  multifile multifile_pos unterminated_block no_final_newline \
  variable line line_not line_nh lineno_decl lineno_default_arg error_pos \
  interface \
  default_args default_arg_commas default_arg_braces noexcept_ge \
  ctor_brace_init ctor_qualified_init \
  trailing_return trailing_requires conversion_op \
  drop_single1 drop_single2 drop_single3 drop_multi1 \
  drop_multi2 implement_template implement_template_free \
  implement_default implement_default_err default_overload \
  nested_class template_base_class func_defs extension_inherit \
  extension_regex_meta extension_scope_colon \
  class_semicolon enum_class_needs static_inline_member \
  conditional_include directive_comments visibility_free_func \
  needs_cycle needs_overload needs_nested needs_no_inline partial_output \
  section_ws disabled_part_file \
  tag_enabled tag_juxtaposed tag_error_msg tag_enabled_drop_msg \
  raw_string unknown_option

all_outputs = $(1).h $(1)_i.h $(1).cc
# The tool must fail, but not by running into the timeout.
must_fail = e=$$?; test $$e -ne 0 -a $$e -ne 124

mapping_inline_src = mapping
mapping_inline_flags = -i

random_inline_src = random
random_inline_flags = -i

static_flags = -i

inline_flags = -i

inline_noinline_src = inline
inline_noinline_flags =

noinline_flags = -i

template_inline_src = template
template_inline_flags = -i

parser_flags = -i

parser_noinline_src = parser
parser_noinline_flags =

multifile_src = multifile1 multifile2
multifile_flags = -i
multifile_extra = multifile-part1.cc multifile-part2.cc

multifile_pos_src   = multifile_pos multifile_pos-b
multifile_pos_flags = -s
multifile_pos_extra = multifile_pos-b.cc

unterminated_block_src      = unterminated_block unterminated_block2
unterminated_block_redirect = ; $(must_fail)
unterminated_block_missing  = $(call all_outputs,unterminated_block)

line_not_src = line
line_not_flags = -l

line_nh_src = line
line_nh_flags = -L

if0_missing_endif_redirect = ; $(must_fail)
if0_missing_endif_missing  = $(call all_outputs,if0_missing_endif)

cond_section_marker_redirect = ; $(must_fail)
cond_section_marker_missing  = $(call all_outputs,cond_section_marker)

error_pos_redirect = ; $(must_fail)
error_pos_missing  = $(call all_outputs,error_pos)

interface_missing = interface.h
interface_extra = interfacepublic.h

drop_single1_src   = dropsection
drop_single1_flags = -s -e "bax"

drop_single2_src   = dropsection
drop_single2_flags = -s -e "bax ixbix"

drop_single3_src   = dropsection
drop_single3_flags = -s -e "bax aba"

drop_multi1_src    = dropsection dropsection-ext
drop_multi1_flags  = -s -e "bax aba"
drop_multi1_extra  = drop_multi1-ext.cc

drop_multi2_src    = dropsection dropsection-ext
drop_multi2_flags  = -s -e "bax aba ext"
drop_multi2_extra  = drop_multi2-ext.cc

implement_default_err_redirect = ; test $$? -ne 0
implement_default_err_missing  = $(call all_outputs,implement_default_err)

enum_class_needs_flags = -i

# Tests without IMPLEMENTATION section produce no .cc file
conditional_include_missing  = conditional_include.cc
directive_comments_missing   = directive_comments.cc
static_inline_member_missing = static_inline_member.cc

visibility_free_func_redirect = ; $(must_fail)
visibility_free_func_missing  = $(call all_outputs,visibility_free_func)

needs_cycle_flags    = -i
needs_cycle_redirect = ; $(must_fail)
needs_cycle_missing  = $(call all_outputs,needs_cycle)

needs_overload_flags = -i

needs_nested_flags = -i

needs_no_inline_flags = -i -w

# An error must not leave any output behind.
partial_output_flags    = -i
partial_output_redirect = ; $(must_fail) && ! test -e partial_output.h \
                            && ! test -e partial_output_i.h
partial_output_missing  = $(call all_outputs,partial_output)

section_ws_extra   = section_ws-foo.cc
section_ws_missing = section_ws.cc

# Note: a stale disabled_part_file-b.cc from an earlier run makes this test
# fail; "make clean" removes it.
disabled_part_file_flags    = -e a
disabled_part_file_redirect = ; ! test -e disabled_part_file-b.cc
disabled_part_file_extra    = disabled_part_file-a.cc
disabled_part_file_missing  = disabled_part_file.cc

tag_enabled_flags = -e tag_defined

tag_juxtaposed_flags    = -s -e a
tag_juxtaposed_redirect = ; $(must_fail)
tag_juxtaposed_missing  = $(call all_outputs,tag_juxtaposed)

tag_error_msg_flags    = -s -e a
tag_error_msg_redirect = ; $(must_fail)
tag_error_msg_missing  = $(call all_outputs,tag_error_msg)

tag_enabled_drop_msg_flags    = -d -e a
tag_enabled_drop_msg_redirect = >tag_enabled_drop_msg.stdout
tag_enabled_drop_msg_extra    = tag_enabled_drop_msg.stdout

unknown_option_flags    = -Z
unknown_option_redirect = ; $(must_fail)
unknown_option_missing  = $(call all_outputs,unknown_option)

random.cpp: combine.py
	$(PYTHON3) $< > $@.new
	mv $@.new $@

clean::
	rm -f random.cpp

test_rules: Makefile
	rm -f $@.new
	for test in $(TOOL_TESTS); \
	  do \
	    echo "ifndef $${test}_src" >> $@.new; \
	    echo "$${test}_src = $${test}" >> $@.new; \
	    echo "endif" >> $@.new; \
	    echo "ifndef $${test}_flags" >> $@.new; \
	    echo "$${test}_flags = " >> $@.new; \
	    echo "endif" >> $@.new; \
	    echo "ifndef $${test}_redirect" >> $@.new; \
	    echo "$${test}_redirect = " >> $@.new;\
	    echo "endif" >> $@.new; \
	    echo "$${test}.cc: \$$(addsuffix .cpp, \$$($${test}_src)) \$$(TOOL_DEPS); \$$(TOOL_RUN) \$$($${test}_flags) -c $${test} \$$(filter-out \$$(TOOL_DEPS), \$$^) 2>$${test}.stderr \$$($${test}_redirect)" >> $@.new; \
	    echo "ifdef $${test}_extra" >> $@.new; \
	    echo "clean:: ; \$$(RM) \$$($${test}_extra)" >> $@.new; \
	    echo "endif" >> $@.new; \
	  done
	mv $@.new $@

include test_rules

clean::
	rm -f $(addsuffix .cc, $(TOOL_TESTS)) \
	  $(addsuffix .h, $(TOOL_TESTS)) \
	  $(addsuffix _i.h, $(TOOL_TESTS)) \
	  $(addsuffix .stderr, $(TOOL_TESTS)) \
	  disabled_part_file-b.cc "section_ws-foo .cc"

.PHONY: test
test: $(addsuffix .t.ok, $(ALL_TESTS))

%.t.ok: %.cc
	@echo -n "Running test $* ... "
ifeq ($(RECREATE_OUTPUT),1)
	@for i in $(filter-out $($*_missing),$*.h $*_i.h $*.cc) $($*_extra); \
	  do cp $$i verify/; done
	@if test -s $*.stderr; then cp $*.stderr verify/; \
	 else rm -f verify/$*.stderr; fi
endif
	@ERROR=0; \
	for i in $(filter-out $($*_missing),$*.h $*_i.h $*.cc) $($*_extra); \
	  do \
	    if ! diff --color -u verify $$i; then ERROR=1; fi; \
	  done; \
	if test -e verify/$*.stderr; then \
	  if ! diff --color -u verify $*.stderr; then ERROR=1; fi; \
	elif test -s $*.stderr; then \
	  echo "Unexpected output on stderr:"; cat $*.stderr; ERROR=1; \
	fi; \
	test $$ERROR -eq 0
	@echo "OK"
	@touch $@

.PHONY: init
init:
	$(MAKE) test RECREATE_OUTPUT=1

# Batch mode: some of the tests above in one run, with the outputs in
# batch/.  error_pos fails; the others must still be written, with stamps,
# and only error_pos may report anything.  The second run must not rewrite
# any output file (-u).  A --batch that is not a file (missing, a directory,
# empty) is a usage error: exit status 2.
BATCH_TESTS = mapping mapping_inline random_inline multifile_pos \
              error_pos drop_multi2 needs_overload line_not
BATCH_OK    = $(filter-out error_pos, $(BATCH_TESTS))
BATCH_RUN   = $(TOOL_RUN) --batch batch.list -j -p batch/ -u \
                2>batch/stderr; test $$? -eq 128 && \
              diff -u verify/error_pos.stderr batch/stderr
batch_line  = $($(1)_flags) --stamp batch/$(1).stamp -c $(1) \
              $(addsuffix .cpp, $($(1)_src))
define newline


endef

.PHONY: test-batch
test-batch: random.cpp test_rules
	$(RM) -r batch
	mkdir batch
	$(file >batch.list,$(foreach t, $(BATCH_TESTS), \
	                     $(call batch_line,$(t))$(newline)))
	$(BATCH_RUN)
	@for t in $(BATCH_OK); do test -e batch/$$t.stamp || exit 1; done
	@! test -e batch/error_pos.stamp
	@for t in $(BATCH_OK); do \
	   for i in $$(cd verify && ls $$t.h $${t}_i.h $$t.cc $$t-*.cc 2>/dev/null); \
	     do diff -u verify/$$i batch/$$i || exit 1; done; \
	 done
	touch batch/ref
	$(BATCH_RUN)
	test -z "$$(find batch -newer batch/ref ! -name '*.stamp' ! -name stderr)"
	for f in batch/missing.list batch ''; do \
	  $(TOOL_RUN) --batch "$$f" 2>batch/stderr; test $$? -eq 2 && \
	  grep -qF "argument --batch: no such file: '$$f'" batch/stderr || exit 1; \
	done
	@echo "Batch test OK"

clean::
	$(RM) -r batch batch.list

# Compare pyprocess with the Perl preprocess on all modules of Fiasco build
# directories (set PARITY_BUILDS here or in Makeconf.local).
PARITY_BUILDS ?=
PARITY_OUT    ?= parity.out
PARITY_FLAGS  ?=

.PHONY: parity
parity:
	@test -n "$(PARITY_BUILDS)" || \
	  { echo "Set PARITY_BUILDS to Fiasco build directories."; exit 1; }
	$(PYTHON3) parity.py $(PARITY_FLAGS) -o $(PARITY_OUT) $(PARITY_BUILDS)

clean::
	$(RM) -r $(PARITY_OUT)

install:
	@echo Not installing tests.

clean::
	$(RM) $(ALL) $(OBJS) *.t.ok

cleanall::      clean
	$(RM) *~ .*.d test_rules
