// AUTOMATICALLY GENERATED -- DO NOT EDIT!         -*- c++ -*-

#pragma once

//
// INTERFACE definition follows
//

#line 2 "needs_no_inline.cpp"

class A
{

public:  
#line 9 "needs_no_inline.cpp"
  void g();
  
#line 11 "needs_no_inline.cpp"
  inline void f();
  
#line 13 "needs_no_inline.cpp"
  inline void h();
};

//
// IMPLEMENTATION of inline functions (and needed classes)
//


#line 10 "needs_no_inline.cpp"

inline void A::f() { g(); }

#line 12 "needs_no_inline.cpp"

inline void A::h() { f(); g(); }
