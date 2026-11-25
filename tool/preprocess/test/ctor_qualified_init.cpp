INTERFACE:

namespace N { struct Base { Base(int) {} }; }

class A : public N::Base
{
};

IMPLEMENTATION:

PUBLIC A::A(int x) : N::Base(x) {}
