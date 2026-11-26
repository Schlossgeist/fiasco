// AUTOMATICALLY GENERATED -- DO NOT EDIT!         -*- c++ -*-

#pragma once

//
// INTERFACE definition follows
//

#line 2 "func_defs.cpp"

class Test
{

public:  
#line 10 "func_defs.cpp"
  void
  func1() const throw();
  
#line 15 "func_defs.cpp"
  void
  func2() throw(int, char const *) override final;
  
#line 20 "func_defs.cpp"
  void
  func3(unsigned) noexcept final override;
  
#line 25 "func_defs.cpp"
  void
  func4(int) noexcept ( this->func2() );
  
#line 30 "func_defs.cpp"
  explicit Test(int) noexcept(true) __attribute__ (( test("str") )) final;
  
#line 35 "func_defs.cpp"
  void
  func5() noexcept ( this->func2() ) [[test(attr)]] [[test2]];
  
#line 40 "func_defs.cpp"
  [[cppattr]] [[another_attr]] static int
  func_attr_no_needs();
  
#line 45 "func_defs.cpp"
  [[anattr]] int
  func_attr_needs();
  
#line 50 "func_defs.cpp"
  int __attribute__((foo("murx("))) [[gnu::cold, deprecated("x(")]]
  func_with_stupid_attributes(Tmpl<Type> x) const && throw() = default;
  
#line 53 "func_defs.cpp"
  static FIASCO_INIT
  void
  func_attribute_macro();
  
#line 63 "func_defs.cpp"
  static FIASCO_INIT_CPU_SFX(setup)
  void
  func_attribute_macro_with_args(int /* FIASCO_INIT( */ x);

private:  
#line 59 "func_defs.cpp"
  Test * NO_INSTRUMENT FIASCO_PURE
  func_attribute_macros_after_ptr() const;
};

#line 68 "func_defs.cpp"
/**
 * This is the comment for `free_function`.
 */
Test const &
free_function(int, long a) noexcept;
