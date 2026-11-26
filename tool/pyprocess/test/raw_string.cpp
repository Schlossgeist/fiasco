INTERFACE:

class A
{
};

IMPLEMENTATION:

PUBLIC void A::f()
{
  char const *s = R"(a"b)";
  char const *t = "{";
  (void)s; (void)t;
}
