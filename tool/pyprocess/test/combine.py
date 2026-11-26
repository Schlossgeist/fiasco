#!/usr/bin/env python3
#
# Generate random.cpp: functions with all combinations of visibility, static, inline (with and
# without NEEDS) and virtual.
#

print('''
INTERFACE:

#include "bar.h"

class Baz;

class Foo : public Bar
{
  // DATA
  int d_data;
  Baz* d_baz;
};

IMPLEMENTATION:

#include "yes.h"
#include <no.h>

class Rambo
{
};

// Try combinations of {PUBLIC|PROTECTED|PRIVATE|} {static|}
// {inline|inline NEEDS[]|} {virtual|}
''')

count = 0
for cls in ('Foo', ''):
  for public in ('PUBLIC', 'PROTECTED', 'PRIVATE', ''):
    for static in ('static', ''):
      for inline in ('inline', 'inline NEEDS [Rambo,"yes.h"]', 'inline NEEDS[Rambo, "yes.h"]', ''):
        for virtual in ('virtual', ''):
          if public and not cls:
            continue
          if virtual and (static or not cls):
            continue
          print(f'{public} {virtual} {static} {inline}')
          scope = cls + '::' if cls else ''
          print(f'void {scope}function{count}() {{}}\n')
          count += 1
