"""Owned noninteractive Windows station. No global input or cursor recovery path."""
from __future__ import annotations
import ctypes as C
from ctypes import wintypes as W
from pathlib import Path
import subprocess
import time
import uuid


class StartupInfo(C.Structure):
    _fields_ = [("cb", W.DWORD), ("lpReserved", W.LPWSTR), ("lpDesktop", W.LPWSTR),
                ("lpTitle", W.LPWSTR), ("dwX", W.DWORD), ("dwY", W.DWORD),
                ("dwXSize", W.DWORD), ("dwYSize", W.DWORD), ("dwXCountChars", W.DWORD),
                ("dwYCountChars", W.DWORD), ("dwFillAttribute", W.DWORD), ("dwFlags", W.DWORD),
                ("wShowWindow", W.WORD), ("cbReserved2", W.WORD), ("lpReserved2", C.c_void_p),
                ("hStdInput", W.HANDLE), ("hStdOutput", W.HANDLE), ("hStdError", W.HANDLE)]


class ProcessInfo(C.Structure):
    _fields_ = [("hProcess", W.HANDLE), ("hThread", W.HANDLE),
                ("dwProcessId", W.DWORD), ("dwThreadId", W.DWORD)]


CALLBACK = C.WINFUNCTYPE(W.BOOL, W.HWND, W.LPARAM)


class WindowStation:
    def __init__(self, game_dir: Path):
        self.game_dir = game_dir.resolve(strict=True)
        self.u = C.WinDLL("user32", use_last_error=True)
        self.k = C.WinDLL("kernel32", use_last_error=True)
        signatures = [
            (self.u, "CreateWindowStationW", [W.LPCWSTR, W.DWORD, W.DWORD, C.c_void_p], W.HANDLE),
            (self.u, "CloseWindowStation", [W.HANDLE], W.BOOL),
            (self.u, "GetProcessWindowStation", [], W.HANDLE),
            (self.u, "SetProcessWindowStation", [W.HANDLE], W.BOOL),
            (self.u, "GetUserObjectInformationW", [W.HANDLE, C.c_int, C.c_void_p, W.DWORD, C.POINTER(W.DWORD)], W.BOOL),
            (self.u, "CreateDesktopW", [W.LPCWSTR, W.LPCWSTR, C.c_void_p, W.DWORD, W.DWORD, C.c_void_p], W.HANDLE),
            (self.u, "CloseDesktop", [W.HANDLE], W.BOOL),
            (self.u, "EnumDesktopWindows", [W.HANDLE, CALLBACK, W.LPARAM], W.BOOL),
            (self.u, "GetWindowThreadProcessId", [W.HWND, C.POINTER(W.DWORD)], W.DWORD),
            (self.u, "GetThreadDesktop", [W.DWORD], W.HANDLE),
            (self.u, "GetClassNameW", [W.HWND, W.LPWSTR, C.c_int], C.c_int),
            (self.u, "GetClientRect", [W.HWND, C.POINTER(W.RECT)], W.BOOL),
            (self.u, "PostMessageW", [W.HWND, W.UINT, W.WPARAM, W.LPARAM], W.BOOL),
            (self.u, "GetClipCursor", [C.POINTER(W.RECT)], W.BOOL),
            (self.k, "CreateProcessW", [W.LPCWSTR, W.LPWSTR, C.c_void_p, C.c_void_p, W.BOOL, W.DWORD,
                                       C.c_void_p, W.LPCWSTR, C.POINTER(StartupInfo), C.POINTER(ProcessInfo)], W.BOOL),
            (self.k, "CloseHandle", [W.HANDLE], W.BOOL),
            (self.k, "WaitForSingleObject", [W.HANDLE, W.DWORD], W.DWORD),
            (self.k, "TerminateProcess", [W.HANDLE, W.UINT], W.BOOL),
        ]
        for dll, name, args, result in signatures:
            function = getattr(dll, name)
            function.argtypes = args
            function.restype = result
        self.ws = self.desktop = self.proc = self.hwnd = None
        self.actions = []
        self.before_clip = self.clip()
        original = self.u.GetProcessWindowStation()
        original_name = self.name(original)
        requested = "M2SGuard_" + uuid.uuid4().hex
        self.ws = self.u.CreateWindowStationW(requested, 0, 0x37F, None)
        self.anonymous = False
        if not self.ws:
            error = C.get_last_error()
            if error != 5:
                raise C.WinError(error)
            self.ws = self.u.CreateWindowStationW(None, 0, 0x37F, None)
            self.anonymous = True
        if not self.ws:
            raise C.WinError(C.get_last_error())
        try:
            self.station_name = self.name(self.ws)
            if self.station_name.casefold() in ("winsta0", original_name.casefold()):
                raise RuntimeError("Refusing interactive/current window station")
            self.desktop_name = "Game_" + uuid.uuid4().hex
            if not self.u.SetProcessWindowStation(self.ws):
                raise C.WinError(C.get_last_error())
            try:
                # No SWITCHDESKTOP permission requested.
                self.desktop = self.u.CreateDesktopW(self.desktop_name, None, None, 0, 0xC7, None)
                error = C.get_last_error()
            finally:
                if not self.u.SetProcessWindowStation(original):
                    raise RuntimeError("Failed to restore controller window station")
            if not self.desktop:
                raise C.WinError(error)
        except BaseException:
            if self.desktop:
                self.u.CloseDesktop(self.desktop)
                self.desktop = None
            self.u.CloseWindowStation(self.ws)
            self.ws = None
            raise

    def name(self, handle):
        length = W.DWORD()
        self.u.GetUserObjectInformationW(handle, 2, None, 0, C.byref(length))
        if not length.value:
            raise C.WinError(C.get_last_error())
        buffer = C.create_unicode_buffer(length.value // 2 + 1)
        if not self.u.GetUserObjectInformationW(handle, 2, buffer, C.sizeof(buffer), C.byref(length)):
            raise C.WinError(C.get_last_error())
        return buffer.value

    def clip(self):
        rect = W.RECT()
        if not self.u.GetClipCursor(C.byref(rect)):
            raise C.WinError(C.get_last_error())
        return [rect.left, rect.top, rect.right, rect.bottom]

    def spawn(self, argv):
        if self.proc:
            raise RuntimeError("Only one owned process per station controller")
        if argv.count("--gameDir") != 1 or any(str(a).startswith("@") for a in argv):
            raise ValueError("Expected explicit dedicated gameDir and no argfiles")
        if Path(argv[argv.index("--gameDir") + 1]).resolve() != self.game_dir:
            raise ValueError("gameDir mismatch")
        exe = Path(argv[0]).resolve(strict=True)
        startup = StartupInfo()
        startup.cb = C.sizeof(startup)
        startup.lpDesktop = self.station_name + "\\" + self.desktop_name
        startup.dwFlags = 0x80 | 0x100  # prevent cursor feedback; owned process logs
        import os, msvcrt
        output = open(self.game_dir / 'console-output.txt', 'wb')
        input_file = open(os.devnull, 'rb')
        output_handle = msvcrt.get_osfhandle(output.fileno())
        input_handle = msvcrt.get_osfhandle(input_file.fileno())
        os.set_handle_inheritable(output_handle, True)
        os.set_handle_inheritable(input_handle, True)
        startup.hStdOutput = startup.hStdError = output_handle
        startup.hStdInput = input_handle
        info = ProcessInfo()
        command = C.create_unicode_buffer(subprocess.list2cmdline(list(map(str, argv))))
        try:
            if not self.k.CreateProcessW(str(exe), command, None, None, True, 0x08000000,
                                         None, str(self.game_dir), C.byref(startup), C.byref(info)):
                raise C.WinError(C.get_last_error())
        finally:
            output.close()
            input_file.close()
        self.k.CloseHandle(info.hThread)
        self.proc = info
        import psutil
        process = psutil.Process(info.dwProcessId)
        if Path(process.cwd()).resolve() != self.game_dir:
            self.k.TerminateProcess(info.hProcess, 1)
            raise RuntimeError("Owned child cwd mismatch")
        self.actions.append({"action": "spawn", "pid": info.dwProcessId,
                             "cwd": str(self.game_dir), "lpDesktop": startup.lpDesktop})
        return info.dwProcessId

    def alive(self):
        if not self.proc:
            return False
        result = self.k.WaitForSingleObject(self.proc.hProcess, 0)
        if result not in (0, 258):
            raise C.WinError(C.get_last_error())
        return result == 258

    def wait_window(self, timeout=180):
        end = time.monotonic() + timeout
        while time.monotonic() < end:
            if not self.alive():
                raise RuntimeError("Owned client exited before GLFW window appeared")
            rows = []
            def visit(hwnd, _):
                pid = W.DWORD()
                thread = self.u.GetWindowThreadProcessId(hwnd, C.byref(pid))
                if pid.value == self.proc.dwProcessId:
                    cls = C.create_unicode_buffer(256)
                    self.u.GetClassNameW(hwnd, cls, 256)
                    rect = W.RECT()
                    self.u.GetClientRect(hwnd, C.byref(rect))
                    if (cls.value.startswith("GLFW") or cls.value.startswith("SDL")) and rect.right >= 640 and rect.bottom >= 360:
                        rows.append({"hwnd": int(hwnd), "class": cls.value, "thread": thread,
                                     "size": [rect.right, rect.bottom]})
                return True
            C.set_last_error(0)
            enumerated = self.u.EnumDesktopWindows(self.desktop, CALLBACK(visit), 0)
            error = C.get_last_error()
            # An empty newly-created desktop can return false without setting last-error.
            # Never misreport the stale ERROR_INSUFFICIENT_BUFFER from a prior name query.
            if not enumerated and error:
                raise C.WinError(error)
            if rows:
                self.hwnd = rows[0]["hwnd"]
                self.validate()
                return rows[0]
            time.sleep(0.5)
        raise TimeoutError("No owned GLFW render window")

    def validate(self):
        if not self.alive() or not self.hwnd:
            raise RuntimeError("No live owned window")
        pid = W.DWORD()
        thread = self.u.GetWindowThreadProcessId(self.hwnd, C.byref(pid))
        if pid.value != self.proc.dwProcessId:
            raise RuntimeError("Window ownership mismatch")
        # GetThreadDesktop for a thread in another station can be access-denied.
        # Prove membership by enumerating only our held desktop handle instead.
        owned = []
        def visit(hwnd, _):
            if int(hwnd) == self.hwnd:
                owned.append(True)
            return True
        C.set_last_error(0)
        ok = self.u.EnumDesktopWindows(self.desktop, CALLBACK(visit), 0)
        if not ok or not owned:
            raise RuntimeError("Owned HWND no longer belongs to the created desktop")

    def post(self, message, wparam=0, lparam=0):
        self.validate()
        if not self.u.PostMessageW(self.hwnd, message, wparam, lparam):
            raise C.WinError(C.get_last_error())

    def key(self, vk, scan):
        self.post(0x100, vk, 1 | (scan << 16))
        time.sleep(0.08)
        self.post(0x101, vk, 1 | (scan << 16) | (1 << 30) | (1 << 31))
        self.actions.append({"action": "key", "vk": vk, "scan": scan, "time": time.time()})

    def mouse_button(self, button, down):
        if button not in ("left", "right"):
            raise ValueError("Unsupported owned-window mouse button")
        rect = W.RECT()
        if not self.u.GetClientRect(self.hwnd, C.byref(rect)):
            raise C.WinError(C.get_last_error())
        x, y = rect.right // 2, rect.bottom // 2
        position = (y << 16) | x
        self.post(0x200, 0, position)
        message = (0x201 if down else 0x202) if button == "left" else (0x204 if down else 0x205)
        self.post(message, (1 if button == "left" else 2) if down else 0, position)
        self.actions.append({"action": "mouse", "button": button, "down": down, "time": time.time()})

    def release_after_natural_exit(self, timeout_ms=10000):
        """Only release handles after game-menu exit. Never posts WM_CLOSE or kills."""
        if self.proc and self.k.WaitForSingleObject(self.proc.hProcess, timeout_ms) != 0:
            raise RuntimeError('Client did not exit naturally; isolated process retained')
        return self.close()

    def click_client(self, x, y):
        """Click explicit owned-window GUI coordinates, never global input."""
        rect = W.RECT()
        if not self.u.GetClientRect(self.hwnd, C.byref(rect)):
            raise C.WinError(C.get_last_error())
        if not (0 <= x < rect.right and 0 <= y < rect.bottom):
            raise ValueError('GUI click outside client rectangle')
        position = (y << 16) | x
        self.post(0x200, 0, position)
        self.post(0x201, 1, position)
        self.post(0x202, 0, position)
        self.actions.append({'action': 'gui-click', 'x': x, 'y': y, 'time': time.time()})

    def close(self):
        outcome = {"forced_client_stop": False}
        if self.proc:
            if self.alive():
                if self.hwnd:
                    try:
                        self.post(0x10)
                    except (OSError, RuntimeError) as error:
                        outcome["close_message_error"] = repr(error)
                if self.k.WaitForSingleObject(self.proc.hProcess, 10000) == 258:
                    # Handle identifies the exact owned process, immune to PID reuse.
                    if not self.k.TerminateProcess(self.proc.hProcess, 1):
                        raise C.WinError(C.get_last_error())
                    if self.k.WaitForSingleObject(self.proc.hProcess, 10000) != 0:
                        raise RuntimeError("Owned child did not terminate")
                    outcome["forced_client_stop"] = True
            self.k.CloseHandle(self.proc.hProcess)
            self.proc = None
        if self.desktop:
            if not self.u.CloseDesktop(self.desktop):
                raise C.WinError(C.get_last_error())
            self.desktop = None
        if self.ws:
            if not self.u.CloseWindowStation(self.ws):
                raise C.WinError(C.get_last_error())
            self.ws = None
        outcome["main_clip_after"] = self.clip()
        return outcome
