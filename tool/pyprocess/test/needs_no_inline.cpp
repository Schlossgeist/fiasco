INTERFACE:

class A
{
};

IMPLEMENTATION:

PUBLIC void A::g() {}

PUBLIC inline NEEDS[A::g] void A::f() { g(); }

PUBLIC inline NEEDS[A::f, A::g] void A::h() { f(); g(); }
