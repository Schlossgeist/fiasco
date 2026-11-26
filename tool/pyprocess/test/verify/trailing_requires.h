// AUTOMATICALLY GENERATED -- DO NOT EDIT!         -*- c++ -*-

#pragma once

//
// INTERFACE definition follows
//

#line 2 "trailing_requires.cpp"

class A
{

public:  
#line 9 "trailing_requires.cpp"
  template<int N> void f() requires (N > 0);
};

//
// IMPLEMENTATION of function templates
//


#line 8 "trailing_requires.cpp"

template<int N> void A::f() requires (N > 0) {}
