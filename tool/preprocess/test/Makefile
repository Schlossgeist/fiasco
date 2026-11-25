# scan the L4 global configuration file
L4DIR	?= ../../..
#include $(L4DIR)/mk/Makeconf

TOOL = ../src/preprocess
# Guard against the tool hanging
TOOL_RUN = timeout 10 $(TOOL)

all:: test

# A failed tool run must not leave an up-to-date target behind, or the test
# would pass on the next run.
.DELETE_ON_ERROR:

ALL_TESTS = $(TOOL_TESTS)
TOOL_TESTS = mapping mapping_inline random random_inline extern_c static \
  noinline explicit operator template template_inline c-preproc \
  if0_directives if0_elif if0_nested_paren \
  inline inline_noinline \
  parser parser_noinline \
  comment_in_string comment_url comment_greedy \
  multifile multifile_pos unterminated_block \
  variable line line_not line_nh lineno_decl lineno_default_arg error_pos \
  interface \
  default_args default_arg_commas default_arg_braces noexcept_ge \
  ctor_brace_init ctor_qualified_init \
  drop_single1 drop_single2 drop_single3 drop_multi1 \
  drop_multi2 implement_template implement_template_free \
  implement_default implement_default_err default_overload \
  nested_class template_base_class func_defs extension_inherit \
  extension_regex_meta extension_scope_colon \
  tag_enabled raw_string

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

ifdef_src          = ifdef
ifdef_flags        = -s -e "true"

ifdef1_src         = ifdef1
ifdef1_flags       = -s -e "true"
ifdef1_extra       = ifdef1-more.cpp

implement_default_err_redirect = ; test $$? -ne 0
implement_default_err_missing += implement_default_err.h
implement_default_err_missing += implement_default_err_i.h
implement_default_err_missing += implement_default_err.cc

tag_enabled_src   = tag_enabled
tag_enabled_flags = -e tag_defined

random.cpp: combine.pl
	perl $< > $@.new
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
	    echo "$${test}.cc: \$$(addsuffix .cpp, \$$($${test}_src)) \$$(TOOL); \$$(TOOL_RUN) \$$($${test}_flags) -c $${test} \$$(filter-out \$$(TOOL), \$$^) 2>$${test}.stderr \$$($${test}_redirect)" >> $@.new; \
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
	  $(addsuffix .stderr, $(TOOL_TESTS))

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

install:
	@echo Not installing tests.

clean:: 
	$(RM) $(ALL) $(OBJS) *.t.ok

cleanall::      clean
	$(RM) *~ .*.d test_rules

#include $(DEPS)
