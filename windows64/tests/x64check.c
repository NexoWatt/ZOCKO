/* ZOCKO x64 hardware check. Freestanding, no downloads or system settings. */
#define WINAPI __attribute__((ms_abi))
int WINAPI CreateDirectoryA(const char *, void *);
int WINAPI CopyFileA(const char *, const char *, int);
int WINAPI MessageBoxA(void *,const char *,const char *,unsigned);
void WINAPI ExitProcess(unsigned);
#define DIR "C:\\ZockoTest64"

void WINAPI entry(void) {
#ifdef SETUP
    CreateDirectoryA(DIR, 0);
    int ok=CopyFileA("D:\\Test64.exe", DIR "\\Test64.exe", 0);
    MessageBoxA(0,ok?"x64 installiert. Mit ZOCKO zurueck und Test64.exe auf C starten.":"Installation fehlgeschlagen.", "ZOCKO 64 Bit",ok?64:16);
    ExitProcess(!ok);
#else
    MessageBoxA(0, "64 Bit erfolgreich gestartet. Eingabe mit Enter oder OK testen.", "ZOCKO 64 Bit", 64);
    ExitProcess(0);
#endif
}
