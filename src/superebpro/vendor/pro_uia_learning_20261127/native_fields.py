"""Bounded Win32 property-dialog field access, with no import-time UI access.

Public API:
    snapshot(dlg, pid) -> {control_id: field_record}
    set_field(dlg, pid, cid, want) -> field_record (after verified readback)
    select_tab(dlg, pid, index) -> {index, count, tab_hwnd}
    click_button(dlg, pid, cid) -> posted-action record; caller waits for outcome

Edit/ComboBox values use exact strings; check/radio values use bool. Disabled or
missing required fields, ambiguous visible IDs, truncation, and timeouts fail
explicitly. Snapshot preserves disabled fields for inspection. No source UI
module is imported, no clipboard is touched, and no project is saved here.
"""
from __future__ import annotations

import ctypes
from ctypes import wintypes
import os
import time


MESSAGE_TIMEOUT_MS = 700
TAB_OPERATION_DEADLINE_SECONDS = 5.0
MAX_HANDLES = 384
MAX_DEPTH = 5
MAX_TEXT_CHARS = 32768
MAX_COMBO_ITEMS = 512
READBACK_ATTEMPTS = 8
READBACK_INTERVAL = 0.025

WM_SETTEXT, WM_GETTEXT, WM_GETTEXTLENGTH = 0x000C, 0x000D, 0x000E
WM_COMMAND = 0x0111
BM_GETCHECK, BM_CLICK = 0x00F0, 0x00F5
CB_GETCOUNT, CB_GETCURSEL, CB_GETLBTEXT, CB_GETLBTEXTLEN = 0x0146, 0x0147, 0x0148, 0x0149
CB_SETCURSEL = 0x014E
TCM_GETITEMCOUNT, TCM_GETCURSEL = 0x1304, 0x130B
PSM_SETCURSEL = 0x0400 + 101
EN_CHANGE, EN_KILLFOCUS, CBN_SELCHANGE = 0x0300, 0x0200, 1
GW_CHILD, GW_HWNDNEXT, GWL_STYLE = 5, 2, -16
SMTO_BLOCK, SMTO_ABORTIFHUNG = 0x0001, 0x0002


class NativeFieldError(RuntimeError):
    """The requested operation could not be unambiguously verified."""


class NativeTimeoutError(NativeFieldError):
    pass


def _classify(class_name, style):
    """Pure field classification, independent of a live Windows session."""
    if class_name == "Edit" or class_name.lower().startswith("richedit"):
        return "Edit"
    if class_name == "ComboBox":
        return "ComboBox"
    if class_name == "Button":
        button_style = style & 0xF
        if button_style in (2, 3, 5, 6):
            return "CheckBox"
        if button_style in (4, 9):
            return "RadioButton"
        if button_style in (0, 1, 11, 12, 13, 14, 15):
            return "Button"
    return None


def _field_index(entries):
    """Pure indexing; never silently choose among duplicate visible IDs."""
    result = {}
    for entry in entries:
        if not entry["visible"] or entry.get("type") is None:
            continue
        cid = entry["cid"]
        if cid in result:
            raise NativeFieldError(
                f"Duplicate visible field ID {cid}: HWND {result[cid]['hwnd']} and {entry['hwnd']}")
        result[cid] = entry
    return result


def _required_field(entries, cid, allowed_types=None):
    fields = _field_index(entries)
    if cid not in fields:
        raise NativeFieldError(f"Required visible field ID {cid} is missing")
    entry = fields[cid]
    if not entry["enabled"]:
        raise NativeFieldError(f"Required field ID {cid} is disabled")
    if allowed_types is not None and entry["type"] not in allowed_types:
        raise NativeFieldError(f"Field ID {cid} has unsupported type {entry['type']}")
    return entry


def _combo_index(items, want):
    """Resolve text exactly; duplicate labels are ambiguous, not first-match."""
    if not isinstance(want, str):
        raise NativeFieldError("ComboBox value must be an exact option string")
    matches = [i for i, text in enumerate(items) if text == want]
    if len(matches) != 1:
        raise NativeFieldError(f"Expected one ComboBox option {want!r}, found {len(matches)}")
    return matches[0]


class _Win32:
    def __init__(self):
        if os.name != "nt":
            raise NativeFieldError("Live native-field access requires Windows")
        self.u = ctypes.WinDLL("user32", use_last_error=True)
        self.u.IsWindow.argtypes = [wintypes.HWND]
        self.u.IsWindow.restype = wintypes.BOOL
        self.u.IsWindowVisible.argtypes = [wintypes.HWND]
        self.u.IsWindowVisible.restype = wintypes.BOOL
        self.u.IsWindowEnabled.argtypes = [wintypes.HWND]
        self.u.IsWindowEnabled.restype = wintypes.BOOL
        self.u.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
        self.u.GetWindowThreadProcessId.restype = wintypes.DWORD
        self.u.GetWindow.argtypes = [wintypes.HWND, wintypes.UINT]
        self.u.GetWindow.restype = wintypes.HWND
        self.u.GetParent.argtypes = [wintypes.HWND]
        self.u.GetParent.restype = wintypes.HWND
        self.u.GetDlgCtrlID.argtypes = [wintypes.HWND]
        self.u.GetDlgCtrlID.restype = ctypes.c_int
        self.u.GetClassNameW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
        self.u.GetClassNameW.restype = ctypes.c_int
        self.get_style = getattr(self.u, "GetWindowLongPtrW", self.u.GetWindowLongW)
        self.get_style.argtypes = [wintypes.HWND, ctypes.c_int]
        self.get_style.restype = ctypes.c_ssize_t
        self.u.SendMessageTimeoutW.argtypes = [wintypes.HWND, wintypes.UINT,
            ctypes.c_size_t, ctypes.c_ssize_t, wintypes.UINT, wintypes.UINT,
            ctypes.POINTER(ctypes.c_size_t)]
        self.u.SendMessageTimeoutW.restype = ctypes.c_ssize_t
        self.u.PostMessageW.argtypes = [wintypes.HWND, wintypes.UINT, ctypes.c_size_t, ctypes.c_ssize_t]
        self.u.PostMessageW.restype = wintypes.BOOL

    def guard(self, hwnd, pid):
        if type(hwnd) is not int or hwnd <= 0 or type(pid) is not int or pid <= 0:
            raise NativeFieldError("HWND and PID must be positive integers")
        if not self.u.IsWindow(hwnd):
            raise NativeFieldError(f"HWND {hwnd} no longer exists")
        actual = wintypes.DWORD()
        if not self.u.GetWindowThreadProcessId(hwnd, ctypes.byref(actual)) or actual.value != pid:
            raise NativeFieldError(f"HWND {hwnd} belongs to PID {actual.value}, expected {pid}")

    def send(self, hwnd, pid, message, wp=0, lp=0, *, timeout_ms=MESSAGE_TIMEOUT_MS):
        if type(timeout_ms) is not int or not 1 <= timeout_ms <= 3000:
            raise NativeFieldError("Message timeout must be an integer within 1..3000 ms")
        self.guard(hwnd, pid)
        buffer = ctypes.create_unicode_buffer(lp) if isinstance(lp, str) else None
        pointer = ctypes.cast(buffer, ctypes.c_void_p).value if buffer is not None else int(lp)
        result = ctypes.c_size_t()
        ctypes.set_last_error(0)
        # Permit incoming nonqueued messages while waiting. In particular, do
        # not use SMTO_BLOCK around a page switch in a process holding UIA
        # objects; the target may raise accessibility events during layout.
        # SMTO_ABORTIFHUNG and the explicit timeout remain in force.
        ok = self.u.SendMessageTimeoutW(hwnd, message, wp, pointer,
            SMTO_ABORTIFHUNG, timeout_ms, ctypes.byref(result))
        if not ok:
            raise NativeTimeoutError(
                f"SendMessageTimeoutW failed: HWND={hwnd} message={message:#x} "
                f"timeout_ms={timeout_ms} error={ctypes.get_last_error()}")
        return ctypes.c_ssize_t(result.value).value

    def post(self, hwnd, pid, message, wp=0, lp=0):
        self.guard(hwnd, pid)
        if not self.u.PostMessageW(hwnd, message, wp, lp):
            raise NativeFieldError(f"PostMessageW failed for HWND {hwnd}: {ctypes.get_last_error()}")

    def text(self, hwnd, pid):
        size = self.send(hwnd, pid, WM_GETTEXTLENGTH)
        if size < 0 or size > MAX_TEXT_CHARS:
            raise NativeFieldError(f"Text length {size} outside permitted bounds")
        buffer = ctypes.create_unicode_buffer(size + 1)
        copied = self.send(hwnd, pid, WM_GETTEXT, size + 1, ctypes.cast(buffer, ctypes.c_void_p).value)
        if copied < 0 or copied > size:
            raise NativeFieldError("Invalid WM_GETTEXT result")
        # A value that grew between length/read must not be reported as complete.
        if self.send(hwnd, pid, WM_GETTEXTLENGTH) > size:
            raise NativeFieldError("Text changed/grown during bounded read")
        return buffer.value

    def entries(self, dlg, pid):
        self.guard(dlg, pid)
        queue, seen, result = [(dlg, 0)], set(), []
        while queue:
            parent, depth = queue.pop(0)
            self.guard(parent, pid)
            child = self.u.GetWindow(parent, GW_CHILD)
            if child and depth >= MAX_DEPTH:
                raise NativeFieldError(f"Child traversal exceeds depth {MAX_DEPTH}")
            while child:
                child = int(child)
                if child in seen:
                    raise NativeFieldError("Repeated child HWND during traversal")
                if len(seen) >= MAX_HANDLES:
                    raise NativeFieldError(f"Child traversal exceeds {MAX_HANDLES} handles")
                seen.add(child)
                self.guard(child, pid)
                visible = bool(self.u.IsWindowVisible(child))
                if visible:
                    name = ctypes.create_unicode_buffer(256)
                    if not self.u.GetClassNameW(child, name, len(name)):
                        raise NativeFieldError(f"Cannot read class for HWND {child}")
                    style = self.get_style(child, GWL_STYLE) & 0xFFFFFFFF
                    result.append({"hwnd": child, "cid": self.u.GetDlgCtrlID(child),
                                   "class_name": name.value, "style": style,
                                   "type": _classify(name.value, style), "visible": True,
                                   "enabled": bool(self.u.IsWindowEnabled(child))})
                    queue.append((child, depth + 1))
                child = self.u.GetWindow(child, GW_HWNDNEXT)
        _field_index(result)  # Fail even if an unrelated visible field is ambiguous.
        return result

    def combo_items(self, entry, pid):
        hwnd, style = entry["hwnd"], entry["style"]
        if style & (0x0010 | 0x0020) and not style & 0x0200:
            raise NativeFieldError("Owner-drawn ComboBox without CBS_HASSTRINGS is unsupported")
        count = self.send(hwnd, pid, CB_GETCOUNT)
        if not 0 <= count <= MAX_COMBO_ITEMS:
            raise NativeFieldError(f"ComboBox item count {count} outside permitted bounds")
        result = []
        for index in range(count):
            size = self.send(hwnd, pid, CB_GETLBTEXTLEN, index)
            if not 0 <= size <= MAX_TEXT_CHARS:
                raise NativeFieldError(f"ComboBox item length {size} outside permitted bounds")
            buffer = ctypes.create_unicode_buffer(size + 1)
            copied = self.send(hwnd, pid, CB_GETLBTEXT, index, ctypes.cast(buffer, ctypes.c_void_p).value)
            if copied < 0 or copied > size:
                raise NativeFieldError("Invalid ComboBox text readback")
            result.append(buffer.value)
        return result

    def read(self, entry, pid):
        hwnd, kind = entry["hwnd"], entry["type"]
        self.guard(hwnd, pid)
        record = dict(entry)
        record["enabled"] = bool(self.u.IsWindowEnabled(hwnd))
        if kind in ("Edit", "Button"):
            record["value"] = self.text(hwnd, pid)
        elif kind == "ComboBox":
            selected = self.send(hwnd, pid, CB_GETCURSEL)
            if selected == 0xFFFFFFFF: selected = -1  # 32-bit EBPro CB_ERR across a 64-bit caller.
            items = self.combo_items(entry, pid)
            if selected < -1 or selected >= len(items):
                raise NativeFieldError(f"Invalid ComboBox selection {selected}")
            record.update({"selected_index": selected, "options": items,
                           "value": items[selected] if selected >= 0 else self.text(hwnd, pid)})
        elif kind in ("CheckBox", "RadioButton"):
            state = self.send(hwnd, pid, BM_GETCHECK)
            if state not in (0, 1, 2):
                raise NativeFieldError(f"Invalid check state {state}")
            record["value"] = bool(state) if state in (0, 1) else state
        else:
            raise NativeFieldError(f"Unsupported field type {kind}")
        return record

    def notify(self, entry, pid, code):
        hwnd, cid = entry["hwnd"], entry["cid"]
        self.guard(hwnd, pid)
        if not 0 <= cid <= 0xFFFF:
            raise NativeFieldError(f"Control ID {cid} cannot be encoded in WM_COMMAND")
        parent = self.u.GetParent(hwnd)
        if not parent:
            raise NativeFieldError("Field has no notification parent")
        self.send(int(parent), pid, WM_COMMAND, (code << 16) | cid, hwnd)


def snapshot(dlg, pid):
    """Read visible supported fields, including disabled fields; duplicates fail."""
    api = _Win32()
    return {cid: api.read(entry, pid) for cid, entry in _field_index(api.entries(dlg, pid)).items()}


def read_field(dlg, pid, cid, timeout=3.0):
    """Wait for one required field after an asynchronous page switch; read it."""
    api = _Win32()
    deadline = time.monotonic() + timeout
    while True:
        fields = _field_index(api.entries(dlg, pid))
        if cid in fields:
            return api.read(fields[cid], pid)
        if time.monotonic() >= deadline:
            raise NativeFieldError(f'Required field ID {cid} did not appear after page switch')
        time.sleep(0.025)


def set_field(dlg, pid, cid, want):
    """Change one required field and verify its value; never skip missing fields."""
    api = _Win32()
    entry = _required_field(api.entries(dlg, pid), cid, {"Edit", "ComboBox", "CheckBox", "RadioButton"})
    hwnd, kind = entry["hwnd"], entry["type"]
    if kind in ("Edit", "ComboBox") and not isinstance(want, str):
        raise NativeFieldError(f"{kind} requires a string value")
    if kind in ("CheckBox", "RadioButton") and type(want) is not bool:
        raise NativeFieldError(f"{kind} requires a bool value")
    before = api.read(entry, pid)
    if not before["enabled"]:
        raise NativeFieldError(f"Required field ID {cid} became disabled")
    if type(before["value"]) is type(want) and before["value"] == want:
        return before
    if kind == "Edit":
        if not api.send(hwnd, pid, WM_SETTEXT, 0, want):
            raise NativeFieldError(f"Field ID {cid} rejected WM_SETTEXT")
        api.notify(entry, pid, EN_CHANGE)
        api.notify(entry, pid, EN_KILLFOCUS)
    elif kind == "ComboBox":
        index = _combo_index(before["options"], want)
        if api.send(hwnd, pid, CB_SETCURSEL, index) != index:
            raise NativeFieldError(f"Field ID {cid} rejected ComboBox selection")
        api.notify(entry, pid, CBN_SELCHANGE)
    else:
        if kind == "RadioButton" and want is False:
            raise NativeFieldError("Cannot directly clear a selected radio button; select its intended peer")
        api.send(hwnd, pid, BM_CLICK)
    for attempt in range(READBACK_ATTEMPTS):
        after = api.read(entry, pid)
        if type(after["value"]) is type(want) and after["value"] == want:
            return after
        if attempt + 1 < READBACK_ATTEMPTS:
            time.sleep(READBACK_INTERVAL)
    raise NativeFieldError(f"Field ID {cid} readback mismatch: wanted {want!r}, observed {after['value']!r}")


def select_tab(dlg, pid, index):
    """Select a property-sheet tab once, then verify within a 5-second deadline.

    A real page switch can lazily construct controls and validate the old page.
    PSM_SETCURSEL has no pointer arguments: post it once to avoid synchronously
    waiting on page events. Poll only TCM_GETCURSEL; reads retain the 700 ms cap.
    A read timeout can be retried within the deadline; the mutation is not sent
    again. The caller must handle failure/cancel if the requested page never
    becomes current.
    """
    if type(index) is not int or index < 0:
        raise NativeFieldError("Tab index must be a nonnegative integer")
    api = _Win32()
    deadline = time.monotonic() + TAB_OPERATION_DEADLINE_SECONDS

    def remaining_ms(cap=MESSAGE_TIMEOUT_MS):
        remaining = int((deadline - time.monotonic()) * 1000)
        if remaining < 1:
            raise NativeTimeoutError(f"Tab {index} exceeded the 5-second operation deadline")
        return min(cap, remaining)

    candidates = [e for e in api.entries(dlg, pid) if e["class_name"] == "SysTabControl32"]
    if len(candidates) != 1:
        raise NativeFieldError(f"Expected one visible tab control, found {len(candidates)}")
    tab = candidates[0]
    if not tab["enabled"]:
        raise NativeFieldError("Required tab control is disabled")
    count = api.send(tab["hwnd"], pid, TCM_GETITEMCOUNT, timeout_ms=remaining_ms())
    if not 0 <= index < count:
        raise NativeFieldError(f"Tab index {index} outside count {count}")
    current = api.send(tab["hwnd"], pid, TCM_GETCURSEL, timeout_ms=remaining_ms())
    if current == index:
        return {"index": current, "count": count, "tab_hwnd": tab["hwnd"], "changed": False}
    remaining_ms()  # Do not queue a mutation after the operation deadline.
    api.post(dlg, pid, PSM_SETCURSEL, index, 0)  # Exactly one mutation, no pointer arguments.
    actual, last_read_error = current, None
    while time.monotonic() < deadline:
        try:
            actual = api.send(tab["hwnd"], pid, TCM_GETCURSEL, timeout_ms=remaining_ms())
            last_read_error = None
        except NativeTimeoutError as error:
            last_read_error = str(error)
            if time.monotonic() >= deadline:
                break
        if actual == index:
            return {"index": actual, "count": count, "tab_hwnd": tab["hwnd"],
                    "changed": True, "mutation_posted_once": True}
        remaining = deadline - time.monotonic()
        if remaining > 0:
            time.sleep(min(READBACK_INTERVAL, remaining))
    raise NativeTimeoutError(
        f"Tab {index} not verified within 5 seconds after one PSM_SETCURSEL post; "
        f"last observed index={actual}; last read error={last_read_error}")


def click_button(dlg, pid, cid):
    """Post the observed native button notification; works for background dialogs."""
    api = _Win32()
    entry = _required_field(api.entries(dlg, pid), cid, {"Button"})
    if not 0 <= cid <= 0xFFFF: raise NativeFieldError('Button ID outside WM_COMMAND range')
    parent=int(api.u.GetParent(entry['hwnd']))
    api.post(parent, pid, WM_COMMAND, cid, entry['hwnd'])
    return {"posted": True, "hwnd": entry["hwnd"], "cid": cid, "method":"BN_CLICKED", "caller_must_wait": True}
