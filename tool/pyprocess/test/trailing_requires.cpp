INTERFACE:

class A
{
};

IMPLEMENTATION:

PUBLIC template<int N> void A::f() requires (N > 0) {}
