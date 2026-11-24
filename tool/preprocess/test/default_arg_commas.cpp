INTERFACE:

template<typename X, typename Y> struct Foo {};

class A
{
};

IMPLEMENTATION:

PUBLIC void A::k(Foo<int, int> x = Foo<int, int>()) {}

PUBLIC template<typename T = Foo<int, char>, typename = decltype(T(1, 2))>
void A::t(T x = T(1, 2), Foo<T, T> y = Foo<T, T>()) {}

PUBLIC void A::o(int a = 1 >> 2, int b = 1 << 2, bool c = 1 >= 2,
                 bool d = 1 <= 2, bool e = 1 > 2, bool f = 1 == 2) {}
