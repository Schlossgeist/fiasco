// AUTOMATICALLY GENERATED -- DO NOT EDIT!         -*- c++ -*-

#include "parser_noinline.h"
#include "parser_noinline_i.h"


//
// IMPLEMENTATION follows
//

#line 46 "parser.cpp"

// Try to initialize a nested structure object.
struct Foo::Bar some_bar = { 1 };
#line 72 "parser.cpp"

// 
// Try some commented-out code -- only #if 0 supported at the moment.
// 
#if 0

#ifdef FOO
funny
#else
even funnier
#endif

#line 84 "parser.cpp"
#else  // ! 0
#line 85 "parser.cpp"

void find_this ();
#line 87 "parser.cpp"

#if 0
but not this
#line 90 "parser.cpp"
#endif
#line 91 "parser.cpp"

#ifdef HEILIGE_WEIHNACHT
#line 93 "parser.cpp"
static void present_this ();
#line 94 "parser.cpp"
#endif
#line 95 "parser.cpp"

#endif

#line 18 "parser.cpp"


int bar()
{}

#line 22 "parser.cpp"

// Try multiline NEEDS


int baz()
{}

#line 28 "parser.cpp"

// Try NEEDS with more whitespace


int bak()
{}

#line 34 "parser.cpp"

// Try function arguments
unsigned
somefunc(unsigned (*func1)(), 
	 unsigned (*func2)())
{
}

#line 49 "parser.cpp"

// And add a Foo function
void Foo::func()
{}

#line 53 "parser.cpp"

// Try default arguments
void Foo::bar(int i , int j )
{}

#line 57 "parser.cpp"

// Try a constructor with weird syntax

Foo::Foo()
  : something (reinterpret_cast<Bar*>(Baz::bla()))
{}

#line 63 "parser.cpp"

// Try implementing an already-declared function
int 
Foo::alreadythere()
{}

#line 68 "parser.cpp"

int 
Foo::alsoalreadythere()
{}
