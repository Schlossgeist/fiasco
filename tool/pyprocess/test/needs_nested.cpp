INTERFACE:

class O
{
  class I { void x(); };
  void f();
};

IMPLEMENTATION:

IMPLEMENT inline void O::I::x() {}

IMPLEMENT inline NEEDS[O::I::x] void O::f() {}
