INTERFACE:

class A
{
};

IMPLEMENTATION:

enum class E { X };

PUBLIC inline NEEDS[E] int A::f() { return (int)E::X; }
