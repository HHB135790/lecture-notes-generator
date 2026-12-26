/* 讲义生成器 · uninstall.exe 启动壳
 *
 * 安装目录里给朋友一个一眼就认得的卸载入口：双击 uninstall.exe 就会启动
 * 同目录下 Inno Setup 生成的卸载程序（优先 unins000.exe，否则找 unins*.exe）。
 * 如果带命令行参数（例如 /VERYSILENT），原样转给卸载程序。
 *
 * 编译（MinGW-w64 gcc 8.1.0 + windres）：
 *   windres uninstall.rc -O coff -o uninstall.res
 *   gcc -O2 -s -municode -mwindows -o uninstall.exe uninstall_launcher.c uninstall.res -lshell32 -luser32
 *   del uninstall.res
 */
#ifndef UNICODE
#define UNICODE
#endif
#ifndef _UNICODE
#define _UNICODE
#endif
#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#include <shellapi.h>
#include <wchar.h>

static void join_path(wchar_t *out, size_t cap, const wchar_t *dir, const wchar_t *name) {
    wcsncpy(out, dir, cap - 1);
    out[cap - 1] = L'\0';
    size_t len = wcslen(out);
    if (len > 0 && out[len - 1] != L'\\' && len + 1 < cap) {
        out[len++] = L'\\';
        out[len] = L'\0';
    }
    wcsncat(out, name, cap - wcslen(out) - 1);
}

int WINAPI wWinMain(HINSTANCE hInst, HINSTANCE hPrev, PWSTR lpCmdLine, int nShow) {
    (void)hInst; (void)hPrev; (void)nShow;
    wchar_t exe[MAX_PATH];
    DWORD n = GetModuleFileNameW(NULL, exe, MAX_PATH);
    if (n == 0 || n >= MAX_PATH) return 1;
    wchar_t *slash = wcsrchr(exe, L'\\');
    if (!slash) return 1;
    wchar_t dir[MAX_PATH];
    size_t dlen = (size_t)(slash - exe) + 1;
    if (dlen >= MAX_PATH) return 1;
    wmemcpy(dir, exe, dlen);
    dir[dlen] = L'\0';

    wchar_t unins[MAX_PATH];
    join_path(unins, MAX_PATH, dir, L"unins000.exe");
    if (GetFileAttributesW(unins) == INVALID_FILE_ATTRIBUTES) {
        wchar_t pat[MAX_PATH];
        join_path(pat, MAX_PATH, dir, L"unins*.exe");
        WIN32_FIND_DATAW fd;
        HANDLE h = FindFirstFileW(pat, &fd);
        if (h == INVALID_HANDLE_VALUE) {
            MessageBoxW(NULL, L"找不到卸载程序（unins*.exe），可能已经卸载过了。", L"讲义生成器 · 卸载", MB_OK | MB_ICONERROR);
            return 1;
        }
        BOOL found = FALSE;
        do {
            if (fd.dwFileAttributes & FILE_ATTRIBUTE_DIRECTORY) continue;
            join_path(unins, MAX_PATH, dir, fd.cFileName);
            found = TRUE;
            break;
        } while (FindNextFileW(h, &fd));
        FindClose(h);
        if (!found) {
            MessageBoxW(NULL, L"找不到卸载程序（unins*.exe），可能已经卸载过了。", L"讲义生成器 · 卸载", MB_OK | MB_ICONERROR);
            return 1;
        }
    }

    SHELLEXECUTEINFOW sei;
    ZeroMemory(&sei, sizeof(sei));
    sei.cbSize = sizeof(sei);
    sei.fMask = SEE_MASK_NOCLOSEPROCESS;
    sei.lpVerb = L"open";
    sei.lpFile = unins;
    sei.lpParameters = (lpCmdLine && lpCmdLine[0]) ? lpCmdLine : NULL;
    sei.lpDirectory = dir;
    sei.nShow = SW_SHOWNORMAL;
    if (!ShellExecuteExW(&sei)) {
        MessageBoxW(NULL, L"无法启动卸载程序，请到「设置 → 应用」里找到「讲义生成器」再卸载。", L"讲义生成器 · 卸载", MB_OK | MB_ICONERROR);
        return 1;
    }
    if (sei.hProcess) CloseHandle(sei.hProcess);
    return 0;
}
