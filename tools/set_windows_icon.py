"""Set executable icon resources from an ICO using the Windows resource API."""
import ctypes
from ctypes import wintypes
from pathlib import Path
import struct
import sys


def set_icon(executable, icon):
    api = ctypes.WinDLL('kernel32', use_last_error=True)
    api.BeginUpdateResourceW.argtypes = [wintypes.LPCWSTR, wintypes.BOOL]
    api.BeginUpdateResourceW.restype = wintypes.HANDLE
    api.UpdateResourceW.argtypes = [wintypes.HANDLE, ctypes.c_void_p, ctypes.c_void_p,
                                   wintypes.WORD, ctypes.c_void_p, wintypes.DWORD]
    api.UpdateResourceW.restype = wintypes.BOOL
    api.EndUpdateResourceW.argtypes = [wintypes.HANDLE, wintypes.BOOL]
    api.EndUpdateResourceW.restype = wintypes.BOOL
    data = Path(icon).read_bytes()
    reserved, kind, count = struct.unpack_from('<HHH', data)
    if reserved or kind != 1 or not count:
        raise ValueError('Invalid ICO')
    handle = api.BeginUpdateResourceW(str(Path(executable).resolve()), False)
    if not handle:
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        group = bytearray(struct.pack('<HHH', 0, 1, count))
        for index in range(count):
            entry = struct.unpack_from('<BBBBHHII', data, 6 + index * 16)
            width, height, colors, zero, planes, bits, size, offset = entry
            payload = data[offset:offset + size]
            buffer = ctypes.create_string_buffer(payload)
            if not api.UpdateResourceW(handle, 3, index + 1, 1033, buffer, len(payload)):
                raise ctypes.WinError(ctypes.get_last_error())
            group += struct.pack('<BBBBHHIH', width, height, colors, zero, planes, bits, size, index + 1)
        buffer = ctypes.create_string_buffer(bytes(group))
        if not api.UpdateResourceW(handle, 14, 1, 1033, buffer, len(group)):
            raise ctypes.WinError(ctypes.get_last_error())
    except BaseException:
        api.EndUpdateResourceW(handle, True)
        raise
    if not api.EndUpdateResourceW(handle, False):
        raise ctypes.WinError(ctypes.get_last_error())


if __name__ == '__main__':
    set_icon(*sys.argv[1:])
