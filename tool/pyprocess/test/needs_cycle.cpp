INTERFACE:

class A
{
};

IMPLEMENTATION:

PUBLIC inline NEEDS[A::g] void A::f() {}

PUBLIC inline NEEDS[A::h] void A::g() {}

PUBLIC inline NEEDS[A::g] void A::h() {}
