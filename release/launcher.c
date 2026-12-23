// AI Model Trim.exe: opens the app from its own folder with its own Python. Nothing else on the computer is used.
#include <windows.h>
#include <stdio.h>
#include <wchar.h>
static wchar_t home[2048];
static int msg(const wchar_t *t) { MessageBoxW(NULL, t, L"AI Model Trim", MB_OK | MB_ICONWARNING); return 1; }
static int here(const wchar_t *p) { wchar_t f[4096]; _snwprintf(f, 4095, L"%ls\\%ls", home, p); f[4095] = 0; return GetFileAttributesW(f) != INVALID_FILE_ATTRIBUTES; }
static int run(const wchar_t *exe, const wchar_t *script, DWORD flags, int wait, DWORD *code) {
    wchar_t app[4096], line[8192]; STARTUPINFOW si = { sizeof si }; PROCESS_INFORMATION pi;
    _snwprintf(app, 4095, L"%ls\\python\\%ls", home, exe); app[4095] = 0;
    _snwprintf(line, 8191, L"\"%ls\" \"%ls\\app\\%ls\"", app, home, script); line[8191] = 0;
    if (!CreateProcessW(app, line, NULL, NULL, FALSE, flags, NULL, home, &si, &pi)) return 0;
    if (wait) { WaitForSingleObject(pi.hProcess, INFINITE); GetExitCodeProcess(pi.hProcess, code); }
    CloseHandle(pi.hProcess); CloseHandle(pi.hThread); return 1;
}
static int checked(void) {      // the self-check writes "OK 1" on its first line when everything worked
    wchar_t p[4096]; char b[8] = ""; DWORD n = 0; HANDLE f;
    _snwprintf(p, 4095, L"%ls\\data\\selfcheck.txt", home); p[4095] = 0;
    f = CreateFileW(p, GENERIC_READ, FILE_SHARE_READ, NULL, OPEN_EXISTING, 0, NULL); if (f == INVALID_HANDLE_VALUE) return 0;
    ReadFile(f, b, 4, &n, NULL); CloseHandle(f); return n == 4 && !memcmp(b, "OK 1", 4);
}
static int can_write(void) {
    wchar_t p[4096]; HANDLE f; _snwprintf(p, 4095, L"%ls\\write-test.tmp", home); p[4095] = 0;
    f = CreateFileW(p, GENERIC_WRITE, 0, NULL, CREATE_ALWAYS, FILE_FLAG_DELETE_ON_CLOSE, NULL); if (f == INVALID_HANDLE_VALUE) return 0;
    CloseHandle(f); return 1;
}
int WINAPI wWinMain(HINSTANCE a, HINSTANCE b, PWSTR c, int d) {
    wchar_t *s; DWORD code = 0, n = GetModuleFileNameW(NULL, home, 2000);
    if (!n || n >= 2000 || !(s = wcsrchr(home, L'\\'))) return msg(L"This folder name is too long. Move the folder to a shorter place, for example D:\\AI Model Trim.");
    *s = 0; SetEnvironmentVariableW(L"PYTHONDONTWRITEBYTECODE", L"1");
    if (!here(L"python\\pythonw.exe") || !here(L"app\\server.py") || !here(L"engine\\llama-quantize.exe"))
        return msg(L"Some files are missing.\n\nIf you opened this from inside the ZIP: right-click the ZIP, choose \"Extract All\", and open AI Model Trim in the new folder.\n\nKeep all files together. The app needs its whole folder.");
    if (!can_write()) return msg(L"The app can't save files in this folder.\n\nMove the whole folder to a normal place, for example your Documents folder or another drive. Not \"Program Files\".");
    if (!checked() && (!run(L"python.exe", L"selfcheck.py", CREATE_NEW_CONSOLE, 1, &code) || code))
        return msg(L"The first check found a problem, so the app was not opened.\n\nThe details are in the file data\\selfcheck.txt. You can send that file with a problem report on GitHub.");
    if (!run(L"pythonw.exe", L"server.py", 0, 0, &code)) return msg(L"The app could not be started. A security program may have blocked it.");
    return 0;
}
