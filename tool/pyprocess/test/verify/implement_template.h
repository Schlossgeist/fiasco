// AUTOMATICALLY GENERATED -- DO NOT EDIT!         -*- c++ -*-

#pragma once

//
// INTERFACE definition follows
//

#line 2 "implement_template.cpp"

template< typename T >
class Test
{
public:
  void test_func();

public:  
#line 22 "implement_template.cpp"
  // comment 1
  
  
  
  
  // comment 2
  template< typename X, typename X2 > void __attribute__((deprecated))
  test_func2();
};

//
// IMPLEMENTATION of function templates
//


#line 12 "implement_template.cpp"



// comment
template< typename T > void __attribute__((deprecated))
Test<T>::test_func()
{
}

#line 20 "implement_template.cpp"


// comment 1




// comment 2
template< typename T > template< typename X, typename X2 > void __attribute__((deprecated))
Test<T>::test_func2<X,X2>()
{
}
