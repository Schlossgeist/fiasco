INTERFACE:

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

IMPLEMENTATION:

IMPLEMENT_DEFAULT void A::f(int) {}

IMPLEMENT void A::f(long) {}

IMPLEMENT_DEFAULT template<typename T> T A::g(T const volatile *addr)
{ return *addr; }

IMPLEMENT_OVERRIDE template<typename T> T A::g(T volatile const *)
{ return T(); }

IMPLEMENT_DEFAULT void A::h(char const *, unsigned long) {}

IMPLEMENT_OVERRIDE void A::h(const char *str, const unsigned long len) {}

IMPLEMENT_DEFAULT void A::i() const {}

IMPLEMENT void A::i() {}

IMPLEMENT_DEFAULT void A::j(int) & {}

IMPLEMENT void A::j(int) && {}
