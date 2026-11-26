INTERFACE:

class Test
{
};

IMPLEMENTATION:

PUBLIC
void
Test::func1() const throw()
{}

PUBLIC
void
Test::func2() throw(int, char const *) override final
{};

PUBLIC
void
Test::func3(unsigned) noexcept final override
{}

PUBLIC
void
Test::func4(int) noexcept ( this->func2() )
{}

PUBLIC explicit
Test::Test(int) noexcept(true) __attribute__ (( test("str") )) final
: init(This)
{}

PUBLIC
void
Test::func5() noexcept ( this->func2() ) [[test(attr)]] [[test2]]
{}

PUBLIC [[cppattr]] [[another_attr]] static inline
int
Test::func_attr_no_needs()
{}

PUBLIC [[anattr]] inline NEEDS["bar_fails"]
int
Test::func_attr_needs()
{}

PUBLIC inline
int __attribute__((foo("murx("))) [[gnu::cold, deprecated("x(")]]
Test::func_with_stupid_attributes(Tmpl<Type> x) const && throw() = default;

PUBLIC static FIASCO_INIT
void
Test::func_attribute_macro()
{}

PRIVATE inline
Test * NO_INSTRUMENT FIASCO_PURE
Test::func_attribute_macros_after_ptr() const
{ return 0; }

PUBLIC static inline FIASCO_INIT_CPU_SFX(setup)
void
Test::func_attribute_macro_with_args(int /* FIASCO_INIT( */ x)
{}

/**
 * This is the comment for `free_function`.
 */
Test const &
free_function(int, long a) noexcept
{
  return Test(a);
}
