INTERFACE:

namespace N { struct X {}; }
struct B {};

template<typename T = N::X> class A
{
};

IMPLEMENTATION:

EXTENSION class A : public B { int e; };
