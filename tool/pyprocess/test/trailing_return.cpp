INTERFACE:

class A
{
};

IMPLEMENTATION:

PUBLIC auto A::g() -> decltype(int(0)) { return 0; }
