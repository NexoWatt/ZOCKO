/* A benign Win32 test pair, built locally without a C runtime. */
#define WINAPI __attribute__((stdcall))
int WINAPI CreateDirectoryA(const char *, void *);
int WINAPI CopyFileA(const char *, const char *, int);
int WINAPI MessageBoxA(void *, const char *, const char *, unsigned);
void WINAPI ExitProcess(unsigned);
#define DIR "C:\\ZOCKO Test"

void entry(void) {
#ifdef SETUP
    CreateDirectoryA(DIR, 0);
    if (!CopyFileA("demo.exe", DIR "\\game.exe", 0)) ExitProcess(1);
    MessageBoxA(0, "Win32 in ZOCKO - installed", "ZOCKO 0.9", 64);
#else
    CreateDirectoryA(DIR "\\started", 0);
    MessageBoxA(0, "Win32 in ZOCKO - OK", "ZOCKO 0.9", 64);
    CreateDirectoryA(DIR "\\keyOK", 0);
    MessageBoxA(0, "Win32 in ZOCKO - OK", "ZOCKO 0.9", 64);
    CreateDirectoryA(DIR "\\tapOK", 0);
#endif
    ExitProcess(0);
}
