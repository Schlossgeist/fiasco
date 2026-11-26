IMPLEMENTATION:

#if 0
int a;
#elif defined(FOO)
int b;
#else
int c;
#endif

#if 0
int d;
#elif 0
int e;
#elif defined(BAR)
int f;
#elif defined(BAZ)
int g;
#endif
