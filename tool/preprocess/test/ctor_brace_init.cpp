INTERFACE:

template<typename T> struct Base { Base(T) {} };
struct M { int a, b; };
template<typename... B> struct P : B... { P(B... b); };

class A : public Base<int>
{
  int a;
  M m;
  int f;
};

IMPLEMENTATION:

PUBLIC A::A(int x) : Base<int>(x), a{x} {}

PUBLIC A::A(long x) noexcept
  : Base<int>{1},   // {
    a{int(x)}, m{M{1, 2}.a, 2},
    f([]{ return 1; }())
{}

IMPLEMENT template<typename... B> P<B...>::P(B... b) : B{b}... {}
