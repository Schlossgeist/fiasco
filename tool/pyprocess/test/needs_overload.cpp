INTERFACE:

class A
{
};

IMPLEMENTATION:

PUBLIC inline NEEDS[A::h] void A::f() { h(); }

PRIVATE inline void A::g(int) {}

PRIVATE inline void A::g(long) {}

PRIVATE inline NEEDS[A::g] void A::h() { g(0); }
