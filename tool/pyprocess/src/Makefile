#
# Makefile for the pyprocess sources
#

# scan the L4 global configuration file
L4DIR	?= ../../..
include $(L4DIR)/mk/Makeconf

-include Makeconf.local

TARGET = pyprocess.py
MODULES = $(wildcard fpp/*.py)

all:: $(TARGET)

install:: all
	-$(INSTALL) -d $(DROPS_STDDIR)/tool/bin $(DROPS_STDDIR)/tool/bin/fpp
	$(INSTALL) -m 755 $(TARGET) $(DROPS_STDDIR)/tool/bin
	$(INSTALL) -m 644 $(MODULES) $(DROPS_STDDIR)/tool/bin/fpp

clean::
	$(RM) -r fpp/__pycache__

cleanall::      clean
	$(RM) *~ .*.d
