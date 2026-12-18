#define WIN32_LEAN_AND_MEAN
#define UNICODE
#include <windows.h>

static WCHAR path[32768], command[32768], exe[32768];
static STARTUPINFOW si;
static PROCESS_INFORMATION pi;

void entry(void) {
    DWORD n = GetModuleFileNameW(NULL, path, 32768);
    if (!n || n > 16000) ExitProcess(1);
    while (n && path[n-1] != L'\\') --n;
    path[n] = 0;
    lstrcpyW(exe,path);
    lstrcatW(exe,L"runtime\\pythonw.exe");
    lstrcpyW(command,L"\"");
    lstrcatW(command,exe);
    lstrcatW(command,L"\" -I -S -B \"");
    lstrcatW(command,path);
    lstrcatW(command,L"core\\windows.py\"");
    si.cb = sizeof(si);
    DWORD status=1;
    SetEnvironmentVariableW(L"TCL_LIBRARY",NULL);
    SetEnvironmentVariableW(L"TK_LIBRARY",NULL);
    SetEnvironmentVariableW(L"TCLLIBPATH",NULL);
    if(CreateProcessW(exe,command,NULL,NULL,FALSE,0,NULL,path,&si,&pi)){
        CloseHandle(pi.hThread);
        WaitForSingleObject(pi.hProcess,INFINITE);
        GetExitCodeProcess(pi.hProcess,&status);
        CloseHandle(pi.hProcess);
    }
    if(status)MessageBoxW(NULL,L"Agate could not start. Extract the entire ZIP into a new folder and try again.",L"Agate",MB_ICONERROR);
    ExitProcess(status);
}
