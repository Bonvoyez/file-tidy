"""맥의 '추가된 날짜'. 파일을 옮기면 지금 시각으로 바뀌므로, 옮기기 전 값을 다시 넣습니다."""

import ctypes
import os
import sys

_ATTR_CMN_ADDEDTIME = 0x10000000
_FSOPT_NOFOLLOW = 1


class _AttrList(ctypes.Structure):
    _fields_ = [("bitmapcount", ctypes.c_ushort), ("reserved", ctypes.c_uint16)] + [
        (name, ctypes.c_uint32) for name in ("common", "vol", "dir", "file", "fork")
    ]


class _Time(ctypes.Structure):
    _fields_ = [("sec", ctypes.c_long), ("nsec", ctypes.c_long)]


class _Reply(ctypes.Structure):
    _pack_ = 4
    _layout_ = "ms"
    _fields_ = [("length", ctypes.c_uint32), ("time", _Time)]


def _call(name, path, buffer):
    libc = ctypes.CDLL(None, use_errno=True)
    wanted = _AttrList(5, 0, _ATTR_CMN_ADDEDTIME, 0, 0, 0, 0)
    return getattr(libc, name)(
        os.fsencode(path), ctypes.byref(wanted), ctypes.byref(buffer),
        ctypes.c_size_t(ctypes.sizeof(buffer)), ctypes.c_ulong(_FSOPT_NOFOLLOW),
    ) == 0


def get(path):
    """(초, 나노초). 맥이 아니거나 알 수 없으면 None."""
    if sys.platform != "darwin":
        return None
    reply = _Reply()
    if not _call("getattrlist", path, reply) or reply.length < ctypes.sizeof(reply):
        return None
    return reply.time.sec, reply.time.nsec


def put(path, value):
    """넣지 못해도 옮기기는 성공한 것이므로 조용히 넘어갑니다."""
    if value is not None and sys.platform == "darwin":
        _call("setattrlist", path, _Time(*value))
