// AUTOMATICALLY GENERATED -- DO NOT EDIT!         -*- c++ -*-

#pragma once

//
// INTERFACE definition follows
//

#line 2 "ctor_brace_init.cpp"

template<typename T> struct Base { Base(T) {} };
#line 4 "ctor_brace_init.cpp"
struct M { int a, b; };
#line 5 "ctor_brace_init.cpp"
template<typename... B> struct P : B... { P(B... b); };
#line 6 "ctor_brace_init.cpp"

class A : public Base<int>
{
  int a;
  M m;
  int f;

public:  
#line 16 "ctor_brace_init.cpp"
  A(int x);
  
#line 18 "ctor_brace_init.cpp"
  A(long x) noexcept;
};

//
// IMPLEMENTATION of function templates
//


#line 23 "ctor_brace_init.cpp"

 template<typename... B> P<B...>::P(B... b) : B{b}... {}
