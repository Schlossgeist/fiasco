// AUTOMATICALLY GENERATED -- DO NOT EDIT!         -*- c++ -*-

#pragma once

//
// INTERFACE definition follows
//

#line 2 "default_arg_commas.cpp"

template<typename X, typename Y> struct Foo {};
#line 4 "default_arg_commas.cpp"

class A
{

public:  
#line 11 "default_arg_commas.cpp"
  void k(Foo<int, int> x = Foo<int, int>());
  
#line 14 "default_arg_commas.cpp"
  template<typename T = Foo<int, char>, typename = decltype(T(1, 2))> void t(T x = T(1, 2), Foo<T, T> y = Foo<T, T>());
  
#line 16 "default_arg_commas.cpp"
  void o(int a = 1 >> 2, int b = 1 << 2, bool c = 1 >= 2,
                   bool d = 1 <= 2, bool e = 1 > 2, bool f = 1 == 2);
};

//
// IMPLEMENTATION of function templates
//


#line 12 "default_arg_commas.cpp"


template<typename T , typename > void A::t(T x , Foo<T, T> y ) {}
