// AUTOMATICALLY GENERATED -- DO NOT EDIT!         -*- c++ -*-

#include "ctor_brace_init.h"
#include "ctor_brace_init_i.h"


//
// IMPLEMENTATION follows
//


#line 15 "ctor_brace_init.cpp"

A::A(int x) : Base<int>(x), a{x} {}

#line 17 "ctor_brace_init.cpp"

A::A(long x) noexcept
  : Base<int>{1},   // {
    a{int(x)}, m{M{1, 2}.a, 2},
    f([]{ return 1; }())
{}
