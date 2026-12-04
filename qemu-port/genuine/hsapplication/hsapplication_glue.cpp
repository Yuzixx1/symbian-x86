// hsapplication_glue.cpp -- EXE entry bridge for the genuine hsapplication.
//
// The port's start.S calls app_main() after the freestanding runtime init;
// the genuine E32Main lives in hsapplication's qmake main().  qmake's
// EPOCEXE wrapper calls main(argc, argv) from E32Main; argv[0] on the
// device is the process image path, mirrored here.
extern int main(int argc, char *argv[]);

extern "C" int app_main(void)
    {
    char arg0[] = "c:\\sys\\bin\\hsapplication.exe";
    char *argv[] = { arg0, 0 };
    return main(1, argv);
    }
