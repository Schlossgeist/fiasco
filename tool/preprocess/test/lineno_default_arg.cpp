INTERFACE:

class A
{
};

IMPLEMENTATION:

PUBLIC void A::f(int a =
                 1)
{
  (void)a;
}

PUBLIC void A::g(int a = /* two
                            lines */ 1, int b = 2)
{
  (void)a; (void)b;
}
