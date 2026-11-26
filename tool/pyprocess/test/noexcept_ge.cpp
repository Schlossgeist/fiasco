INTERFACE:

class A
{
};

IMPLEMENTATION:

PUBLIC void A::f() noexcept(sizeof(int) >= 4) {}
