INTERFACE:

struct B {};
template<typename T> struct Foo {};

template<typename T> class alignas(8) A : public Foo<T*>
{
};

IMPLEMENTATION:

EXTENSION class A : public B { int e; };
