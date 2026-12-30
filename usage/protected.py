"""Windows 当前用户的本机保险库。只处理本应用创建的凭据和接入前的配置备份。"""

import ctypes as ct
import os


class Blob(ct.Structure):
    _fields_ = [("size", ct.c_uint32), ("data", ct.c_void_p)]


def transform(key, raw, protect):
    """以用途和平台为附加熵，防止不同平台的加密记录被交换后发错主机。"""
    if os.name != "nt":
        raise OSError("此系统仅支持单次查询")
    crypt = ct.WinDLL("crypt32", use_last_error=True)
    kernel = ct.WinDLL("kernel32", use_last_error=True)
    call = crypt.CryptProtectData if protect else crypt.CryptUnprotectData
    call.argtypes = [
        ct.POINTER(Blob),
        ct.c_void_p,
        ct.POINTER(Blob),
        ct.c_void_p,
        ct.c_void_p,
        ct.c_uint32,
        ct.POINTER(Blob),
    ]
    call.restype = ct.c_int
    kernel.LocalFree.argtypes = [ct.c_void_p]
    kernel.LocalFree.restype = ct.c_void_p
    data = ct.create_string_buffer(raw)
    tag = ct.create_string_buffer(("Agent Usage/v1/" + key).encode())
    source = Blob(len(raw), ct.addressof(data))
    entropy = Blob(len(tag) - 1, ct.addressof(tag))
    out = Blob()
    try:
        # CRYPTPROTECT_UI_FORBIDDEN。绝不设置整机共享标志或在失败时回退到明文。
        if not call(
            ct.byref(source), None, ct.byref(entropy), None, None, 1, ct.byref(out)
        ):
            raise OSError("本机记录无法由当前用户保护或解锁")
        return ct.string_at(out.data, out.size)
    finally:
        ct.memset(source.data, 0, source.size)
        if out.data:
            ct.memset(out.data, 0, out.size)
            kernel.LocalFree(out.data)


def present(db, key):
    return bool(db.execute("select 1 from protected_data where k=?", (key,)).fetchone())


def save(db, key, data):
    blob = transform(key, data, True)
    db.execute("insert or replace into protected_data values(?,?)", (key, blob))


def get(db, key):
    row = db.execute("select sealed from protected_data where k=?", (key,)).fetchone()
    if not row:
        raise ValueError("本机没有保存此记录")
    return transform(key, row[0], False)


def forget(db, key):
    db.execute("delete from protected_data where k=?", (key,))
