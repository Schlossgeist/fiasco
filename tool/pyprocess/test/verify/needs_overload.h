// AUTOMATICALLY GENERATED -- DO NOT EDIT!         -*- c++ -*-

#pragma once

//
// INTERFACE definition follows
//

#line 2 "needs_overload.cpp"

class A
{

public:  
#line 9 "needs_overload.cpp"
  inline void f();

private:  
#line 11 "needs_overload.cpp"
  inline void g(int);
  
#line 13 "needs_overload.cpp"
  inline void g(long);
  
#line 15 "needs_overload.cpp"
  inline void h();
};

//
// IMPLEMENTATION of inline functions (and needed classes)
//


#line 10 "needs_overload.cpp"

inline void A::g(int) {}

#line 12 "needs_overload.cpp"

inline void A::g(long) {}

#line 14 "needs_overload.cpp"

inline void A::h() { g(0); }

#line 8 "needs_overload.cpp"

inline void A::f() { h(); }
