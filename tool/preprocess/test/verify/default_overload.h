// AUTOMATICALLY GENERATED -- DO NOT EDIT!         -*- c++ -*-

#pragma once

//
// INTERFACE definition follows
//

#line 2 "default_overload.cpp"

class A
{
  void f(int);
  void f(long);
  template<typename T> T g(T const volatile *addr);
  void h(char const *s, unsigned long n);
  void i() const;
  void i();
  void j(int) &;
  void j(int) &&;
};

//
// IMPLEMENTATION of function templates
//


#line 23 "default_overload.cpp"

 template<typename T> T A::g(T volatile const *)
{ return T(); }
