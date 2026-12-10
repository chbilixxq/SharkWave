#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""加密：AES-128（ECB / CBC）+ weapi 混淆。

AES 的三种后端
--------------
1. ``python``  —— 纯标准库实现。**默认后端**，用 T 查表（把 SubBytes /
   ShiftRows / MixColumns 折叠成 4 张 256 项的 32 位查找表）替代逐字节的
   Python 循环，比最初的逐字节实现快两个数量级。
2. ``cryptography`` —— 环境里装了 ``cryptography`` 包时自动启用（C 扩展，
   吞吐是 GB/s 级，且在加解密期间释放 GIL）。
3. ``pycryptodome`` —— 环境里装了 ``pycryptodome`` / ``pycrypto`` 时启用。

后端选择顺序可以用环境变量 ``NCM_CRYPTO_BACKEND`` 覆盖：

``auto``（默认）→ cryptography → pycryptodome → python
``python`` / ``cryptography`` / ``pycryptodome`` → 强制指定

无论用哪个后端，**密文完全一致**（``selftest_crypto`` 会交叉验证），
因此装了加速后端不会改变程序行为，只是更快。
"""
from __future__ import annotations

import base64
import hashlib
import json
import os
import random
from typing import Any, Dict, List, Optional, Tuple

from .constants import WEAPI_IV, WEAPI_PRESET_KEY, WEAPI_RSA_EXPONENT, WEAPI_RSA_MODULUS
from .i18n import t

# --------------------------------------------------------------------------
# 加密：纯标准库实现 AES-128-CBC + weapi 混淆（用于登录等接口）
# --------------------------------------------------------------------------

def _gf_mul(a: int, b: int) -> int:
    """GF(2^8) 乘法（模 0x11b）。"""
    res = 0
    for _ in range(8):
        if b & 1:
            res ^= a
        a = (a << 1) ^ (0x11B if a & 0x80 else 0)
        a &= 0xFF
        b >>= 1
    return res


def _gf_pow(a: int, e: int) -> int:
    res = 1
    while e:
        if e & 1:
            res = _gf_mul(res, a)
        a = _gf_mul(a, a)
        e >>= 1
    return res


def _build_sbox() -> bytes:
    """由有限域逆元 + 仿射变换构造 AES S 盒（避免硬编码 256 字节表）。"""
    sbox = bytearray(256)
    for i in range(256):
        inv = 0 if i == 0 else _gf_pow(i, 254)
        s = inv
        for k in (1, 2, 3, 4):
            s ^= ((inv << k) | (inv >> (8 - k))) & 0xFF
        sbox[i] = s ^ 0x63
    return bytes(sbox)


_AES_SBOX = _build_sbox()
# 逆 S 盒：解密 .ncm 需要 AES-128-ECB 解密
_AES_INV_SBOX = bytes(_AES_SBOX.index(i) for i in range(256))

_RCON = [0x01, 0x02, 0x04, 0x08, 0x10, 0x20, 0x40, 0x80, 0x1B, 0x36, 0x6C]


# --------------------------------------------------------------------------
# T 查表：把 SubBytes + ShiftRows + MixColumns 折叠成 4 张 32 位查找表
# --------------------------------------------------------------------------

def _build_t_tables() -> Tuple[List[int], List[int], List[int], List[int]]:
    """加密用的 T0..T3。

    T0[x] = (2·s<<24) | (s<<16) | (s<<8) | (3·s)
    T1[x] = (3·s<<24) | (2·s<<16) | (s<<8) | s
    T2[x] = s<<24 | (3·s<<16) | (2·s<<8) | s
    T3[x] = s<<24 | s<<16 | (3·s<<8) | (2·s)        （s = S[x]）
    """
    t0 = [0] * 256
    t1 = [0] * 256
    t2 = [0] * 256
    t3 = [0] * 256
    for x in range(256):
        s = _AES_SBOX[x]
        s2 = _gf_mul(s, 2)
        s3 = _gf_mul(s, 3)
        t0[x] = (s2 << 24) | (s << 16) | (s << 8) | s3
        t1[x] = (s3 << 24) | (s2 << 16) | (s << 8) | s
        t2[x] = (s << 24) | (s3 << 16) | (s2 << 8) | s
        t3[x] = (s << 24) | (s << 16) | (s3 << 8) | s2
    return t0, t1, t2, t3


def _build_d_tables() -> Tuple[List[int], List[int], List[int], List[int]]:
    """解密用的 D0..D3（等价逆密码：InvSubBytes + InvShiftRows + InvMixColumns）。"""
    d0 = [0] * 256
    d1 = [0] * 256
    d2 = [0] * 256
    d3 = [0] * 256
    for x in range(256):
        s = _AES_INV_SBOX[x]
        s9 = _gf_mul(s, 9)
        s11 = _gf_mul(s, 11)
        s13 = _gf_mul(s, 13)
        s14 = _gf_mul(s, 14)
        d0[x] = (s14 << 24) | (s9 << 16) | (s13 << 8) | s11
        d1[x] = (s11 << 24) | (s14 << 16) | (s9 << 8) | s13
        d2[x] = (s13 << 24) | (s11 << 16) | (s14 << 8) | s9
        d3[x] = (s9 << 24) | (s13 << 16) | (s11 << 8) | s14
    return d0, d1, d2, d3


_T0, _T1, _T2, _T3 = _build_t_tables()
_D0, _D1, _D2, _D3 = _build_d_tables()


def _aes128_expand_key(key: bytes) -> List[List[int]]:
    """AES-128 密钥扩展，返回 11 个轮密钥（每个 4 个 32 位字）。"""
    if len(key) != 16:
        raise ValueError("AES-128 key must be 16 bytes")
    words: List[List[int]] = [list(key[i * 4:i * 4 + 4]) for i in range(4)]
    for i in range(4, 44):
        temp = list(words[i - 1])
        if i % 4 == 0:
            temp = temp[1:] + temp[:1]                      # RotWord
            temp = [_AES_SBOX[b] for b in temp]             # SubWord
            temp[0] ^= _RCON[i // 4 - 1]
        words.append([words[i - 4][j] ^ temp[j] for j in range(4)])
    round_keys = []
    for r in range(11):
        rk: List[int] = []
        for w in range(4):
            rk.extend(words[r * 4 + w])
        round_keys.append(rk)
    return round_keys


def _inv_mix_key(rk: List[int]) -> List[int]:
    """对 16 字节轮密钥做一次 InvMixColumns。

    逆密码的运算顺序是 InvShiftRows → InvSubBytes → **AddRoundKey** →
    InvMixColumns，而 InvMixColumns 是 GF(2) 线性变换，因此

        InvMixColumns(X ⊕ K) = InvMixColumns(X) ⊕ InvMixColumns(K)

    把轮密钥预先做一次 InvMixColumns，就可以把
    「InvShiftRows + InvSubBytes + InvMixColumns」折叠进查表，
    轮密钥只需在最后异或一次 —— 这就是「等价逆密码」的等价之处。
    """
    out = [0] * 16
    for c in range(4):
        a0, a1, a2, a3 = rk[c * 4:c * 4 + 4]
        out[c * 4 + 0] = (_gf_mul(a0, 14) ^ _gf_mul(a1, 11)
                          ^ _gf_mul(a2, 13) ^ _gf_mul(a3, 9))
        out[c * 4 + 1] = (_gf_mul(a0, 9) ^ _gf_mul(a1, 14)
                          ^ _gf_mul(a2, 11) ^ _gf_mul(a3, 13))
        out[c * 4 + 2] = (_gf_mul(a0, 13) ^ _gf_mul(a1, 9)
                          ^ _gf_mul(a2, 14) ^ _gf_mul(a3, 11))
        out[c * 4 + 3] = (_gf_mul(a0, 11) ^ _gf_mul(a1, 13)
                          ^ _gf_mul(a2, 9) ^ _gf_mul(a3, 14))
    return out


def _round_key_words(round_keys: List[List[int]]) -> List[Tuple[int, int, int, int]]:
    """把「每轮 16 字节」的轮密钥转成「每轮 4 个 32 位字」。"""
    out: List[Tuple[int, int, int, int]] = []
    for rk in round_keys:
        out.append((
            int.from_bytes(rk[0:4], "big"),
            int.from_bytes(rk[4:8], "big"),
            int.from_bytes(rk[8:12], "big"),
            int.from_bytes(rk[12:16], "big"),
        ))
    return out


# 轮密钥的 InvMixColumns 变换结果缓存（key = id(round_keys)，值里持有原对象，
# 防止 id 被回收后复用导致取到错的密钥）
_INV_KEY_CACHE: Dict[int, Any] = {}


def _inv_round_key_words(round_keys: List[List[int]]) -> List[Tuple[int, int, int, int]]:
    """等价逆密码用的轮密钥（第 1..9 轮做 InvMixColumns，第 0 轮保持原样）。"""
    key = id(round_keys)
    hit = _INV_KEY_CACHE.get(key)
    if hit is not None and hit[0] is round_keys:
        return hit[1]
    words = _round_key_words(round_keys)
    transformed: List[Tuple[int, int, int, int]] = [words[0]]
    for rk in round_keys[1:10]:
        mixed = _inv_mix_key(rk)
        transformed.append((
            int.from_bytes(mixed[0:4], "big"),
            int.from_bytes(mixed[4:8], "big"),
            int.from_bytes(mixed[8:12], "big"),
            int.from_bytes(mixed[12:16], "big"),
        ))
    transformed.append(words[10])
    if len(_INV_KEY_CACHE) > 32:          # 防御：不让缓存无限增长
        _INV_KEY_CACHE.clear()
    _INV_KEY_CACHE[key] = (round_keys, transformed)
    return transformed


def _aes128_encrypt_block(block: bytes, round_keys: List[List[int]]) -> bytes:
    """加密一个 16 字节分组（T 查表实现）。"""
    rk = _round_key_words(round_keys)
    s0 = int.from_bytes(block[0:4], "big") ^ rk[0][0]
    s1 = int.from_bytes(block[4:8], "big") ^ rk[0][1]
    s2 = int.from_bytes(block[8:12], "big") ^ rk[0][2]
    s3 = int.from_bytes(block[12:16], "big") ^ rk[0][3]

    t0, t1, t2, t3 = _T0, _T1, _T2, _T3
    sbox = _AES_SBOX
    for rnd in range(1, 10):
        k0, k1, k2, k3 = rk[rnd]
        n0 = (t0[(s0 >> 24) & 0xFF] ^ t1[(s1 >> 16) & 0xFF]
              ^ t2[(s2 >> 8) & 0xFF] ^ t3[s3 & 0xFF] ^ k0)
        n1 = (t0[(s1 >> 24) & 0xFF] ^ t1[(s2 >> 16) & 0xFF]
              ^ t2[(s3 >> 8) & 0xFF] ^ t3[s0 & 0xFF] ^ k1)
        n2 = (t0[(s2 >> 24) & 0xFF] ^ t1[(s3 >> 16) & 0xFF]
              ^ t2[(s0 >> 8) & 0xFF] ^ t3[s1 & 0xFF] ^ k2)
        n3 = (t0[(s3 >> 24) & 0xFF] ^ t1[(s0 >> 16) & 0xFF]
              ^ t2[(s1 >> 8) & 0xFF] ^ t3[s2 & 0xFF] ^ k3)
        s0, s1, s2, s3 = n0, n1, n2, n3

    # 最后一轮：无 MixColumns
    k0, k1, k2, k3 = rk[10]
    n0 = (((sbox[(s0 >> 24) & 0xFF] << 24) | (sbox[(s1 >> 16) & 0xFF] << 16)
           | (sbox[(s2 >> 8) & 0xFF] << 8) | sbox[s3 & 0xFF]) ^ k0)
    n1 = (((sbox[(s1 >> 24) & 0xFF] << 24) | (sbox[(s2 >> 16) & 0xFF] << 16)
           | (sbox[(s3 >> 8) & 0xFF] << 8) | sbox[s0 & 0xFF]) ^ k1)
    n2 = (((sbox[(s2 >> 24) & 0xFF] << 24) | (sbox[(s3 >> 16) & 0xFF] << 16)
           | (sbox[(s0 >> 8) & 0xFF] << 8) | sbox[s1 & 0xFF]) ^ k2)
    n3 = (((sbox[(s3 >> 24) & 0xFF] << 24) | (sbox[(s0 >> 16) & 0xFF] << 16)
           | (sbox[(s1 >> 8) & 0xFF] << 8) | sbox[s2 & 0xFF]) ^ k3)
    return (n0.to_bytes(4, "big") + n1.to_bytes(4, "big")
            + n2.to_bytes(4, "big") + n3.to_bytes(4, "big"))


def _aes128_decrypt_block(block: bytes, round_keys: List[List[int]]) -> bytes:
    """解密一个 16 字节分组（等价逆密码，T 查表实现）。"""
    rk = _inv_round_key_words(round_keys)
    s0 = int.from_bytes(block[0:4], "big") ^ rk[10][0]
    s1 = int.from_bytes(block[4:8], "big") ^ rk[10][1]
    s2 = int.from_bytes(block[8:12], "big") ^ rk[10][2]
    s3 = int.from_bytes(block[12:16], "big") ^ rk[10][3]

    d0, d1, d2, d3 = _D0, _D1, _D2, _D3
    inv = _AES_INV_SBOX
    for rnd in range(9, 0, -1):
        k0, k1, k2, k3 = rk[rnd]
        n0 = (d0[(s0 >> 24) & 0xFF] ^ d1[(s3 >> 16) & 0xFF]
              ^ d2[(s2 >> 8) & 0xFF] ^ d3[s1 & 0xFF] ^ k0)
        n1 = (d0[(s1 >> 24) & 0xFF] ^ d1[(s0 >> 16) & 0xFF]
              ^ d2[(s3 >> 8) & 0xFF] ^ d3[s2 & 0xFF] ^ k1)
        n2 = (d0[(s2 >> 24) & 0xFF] ^ d1[(s1 >> 16) & 0xFF]
              ^ d2[(s0 >> 8) & 0xFF] ^ d3[s3 & 0xFF] ^ k2)
        n3 = (d0[(s3 >> 24) & 0xFF] ^ d1[(s2 >> 16) & 0xFF]
              ^ d2[(s1 >> 8) & 0xFF] ^ d3[s0 & 0xFF] ^ k3)
        s0, s1, s2, s3 = n0, n1, n2, n3

    # 最后一轮：InvShiftRows + InvSubBytes + AddRoundKey（无 InvMixColumns）
    k0, k1, k2, k3 = rk[0]
    n0 = (((inv[(s0 >> 24) & 0xFF] << 24) | (inv[(s3 >> 16) & 0xFF] << 16)
           | (inv[(s2 >> 8) & 0xFF] << 8) | inv[s1 & 0xFF]) ^ k0)
    n1 = (((inv[(s1 >> 24) & 0xFF] << 24) | (inv[(s0 >> 16) & 0xFF] << 16)
           | (inv[(s3 >> 8) & 0xFF] << 8) | inv[s2 & 0xFF]) ^ k1)
    n2 = (((inv[(s2 >> 24) & 0xFF] << 24) | (inv[(s1 >> 16) & 0xFF] << 16)
           | (inv[(s0 >> 8) & 0xFF] << 8) | inv[s3 & 0xFF]) ^ k2)
    n3 = (((inv[(s3 >> 24) & 0xFF] << 24) | (inv[(s2 >> 16) & 0xFF] << 16)
           | (inv[(s1 >> 8) & 0xFF] << 8) | inv[s0 & 0xFF]) ^ k3)
    return (n0.to_bytes(4, "big") + n1.to_bytes(4, "big")
            + n2.to_bytes(4, "big") + n3.to_bytes(4, "big"))


# --------------------------------------------------------------------------
# 后端抽象：纯 Python / cryptography / pycryptodome
# --------------------------------------------------------------------------

BACKEND_ENV = "NCM_CRYPTO_BACKEND"
BACKEND_AUTO = "auto"
BACKEND_PYTHON = "python"
BACKEND_CRYPTOGRAPHY = "cryptography"
BACKEND_PYCRYPTODOME = "pycryptodome"


class CryptoBackend:
    """AES 后端接口。"""

    name = BACKEND_PYTHON

    def ecb_encrypt(self, data: bytes, key: bytes) -> bytes:
        raise NotImplementedError

    def ecb_decrypt(self, data: bytes, key: bytes) -> bytes:
        raise NotImplementedError

    def cbc_encrypt(self, data: bytes, key: bytes, iv: bytes) -> bytes:
        raise NotImplementedError


class PythonBackend(CryptoBackend):
    """纯标准库后端（T 查表）。默认后端，无任何第三方依赖。"""

    name = BACKEND_PYTHON

    def ecb_encrypt(self, data: bytes, key: bytes) -> bytes:
        round_keys = _aes128_expand_key(key)
        return b"".join(
            _aes128_encrypt_block(data[off:off + 16], round_keys)
            for off in range(0, len(data), 16)
        )

    def ecb_decrypt(self, data: bytes, key: bytes) -> bytes:
        round_keys = _aes128_expand_key(key)
        return b"".join(
            _aes128_decrypt_block(data[off:off + 16], round_keys)
            for off in range(0, len(data), 16)
        )

    def cbc_encrypt(self, data: bytes, key: bytes, iv: bytes) -> bytes:
        round_keys = _aes128_expand_key(key)
        out = bytearray()
        prev = iv
        for off in range(0, len(data), 16):
            block = bytes(a ^ b for a, b in zip(data[off:off + 16], prev))
            enc = _aes128_encrypt_block(block, round_keys)
            out.extend(enc)
            prev = enc
        return bytes(out)


class CryptographyBackend(CryptoBackend):
    """``cryptography`` 后端（C 扩展，加解密期间释放 GIL）。"""

    name = BACKEND_CRYPTOGRAPHY

    @staticmethod
    def _cipher(key: bytes, mode: Any) -> Any:
        from cryptography.hazmat.primitives.ciphers import Cipher, algorithms
        return Cipher(algorithms.AES(key), mode)

    def ecb_encrypt(self, data: bytes, key: bytes) -> bytes:
        from cryptography.hazmat.primitives.ciphers import modes
        enc = self._cipher(key, modes.ECB()).encryptor()
        return enc.update(data) + enc.finalize()

    def ecb_decrypt(self, data: bytes, key: bytes) -> bytes:
        from cryptography.hazmat.primitives.ciphers import modes
        dec = self._cipher(key, modes.ECB()).decryptor()
        return dec.update(data) + dec.finalize()

    def cbc_encrypt(self, data: bytes, key: bytes, iv: bytes) -> bytes:
        from cryptography.hazmat.primitives.ciphers import modes
        enc = self._cipher(key, modes.CBC(iv)).encryptor()
        return enc.update(data) + enc.finalize()


class PyCryptodomeBackend(CryptoBackend):
    """``pycryptodome`` 后端（老名字 ``pycrypto``）。

    模式常量直接取自模块本身（``pycryptodome`` 与老 ``pycrypto`` 的取值不同，
    写死数字会静默用错模式）。
    """

    name = BACKEND_PYCRYPTODOME

    @staticmethod
    def _cipher(key: bytes, mode: Any, iv: bytes = b"") -> Any:
        from Crypto.Cipher import AES
        # AES.new 有很多重载，mode 常量（MODE_ECB / MODE_CBC）在类型层面
        # 不是 Literal，只能在这里忽略重载检查
        return AES.new(key, mode, iv) if iv else AES.new(key, mode)  # type: ignore[call-overload]

    def ecb_encrypt(self, data: bytes, key: bytes) -> bytes:
        from Crypto.Cipher import AES
        return self._cipher(key, AES.MODE_ECB).encrypt(data)

    def ecb_decrypt(self, data: bytes, key: bytes) -> bytes:
        from Crypto.Cipher import AES
        return self._cipher(key, AES.MODE_ECB).decrypt(data)

    def cbc_encrypt(self, data: bytes, key: bytes, iv: bytes) -> bytes:
        from Crypto.Cipher import AES
        return self._cipher(key, AES.MODE_CBC, iv).encrypt(data)


def _probe_cryptography() -> Optional[CryptoBackend]:
    try:
        import cryptography  # noqa: F401
        from cryptography.hazmat.primitives.ciphers import Cipher  # noqa: F401
    except Exception:
        return None
    return CryptographyBackend()


def _probe_pycryptodome() -> Optional[CryptoBackend]:
    try:
        from Crypto.Cipher import AES  # noqa: F401
    except Exception:
        return None
    return PyCryptodomeBackend()


def _probe_backends() -> Dict[str, CryptoBackend]:
    found: Dict[str, CryptoBackend] = {BACKEND_PYTHON: PythonBackend()}
    accel = _probe_cryptography()
    if accel is not None:
        found[BACKEND_CRYPTOGRAPHY] = accel
    accel = _probe_pycryptodome()
    if accel is not None:
        found[BACKEND_PYCRYPTODOME] = accel
    return found


_BACKENDS: Optional[Dict[str, CryptoBackend]] = None
_ACTIVE: Optional[CryptoBackend] = None


def available_backends() -> List[str]:
    """当前环境可用的后端（纯 Python 永远可用）。"""
    global _BACKENDS
    if _BACKENDS is None:
        _BACKENDS = _probe_backends()
    return list(_BACKENDS)


def get_backend() -> CryptoBackend:
    """当前生效的后端（按 ``NCM_CRYPTO_BACKEND`` 选择，失败自动回退）。"""
    global _ACTIVE
    if _ACTIVE is not None:
        return _ACTIVE
    global _BACKENDS
    if _BACKENDS is None:
        _BACKENDS = _probe_backends()
    wanted = str(os.environ.get(BACKEND_ENV, BACKEND_AUTO) or BACKEND_AUTO).strip().lower()
    if wanted in (BACKEND_AUTO, ""):
        for name in (BACKEND_CRYPTOGRAPHY, BACKEND_PYCRYPTODOME, BACKEND_PYTHON):
            if name in _BACKENDS:
                _ACTIVE = _BACKENDS[name]
                break
    elif wanted in _BACKENDS:
        _ACTIVE = _BACKENDS[wanted]
    else:
        _ACTIVE = _BACKENDS[BACKEND_PYTHON]
    assert _ACTIVE is not None
    return _ACTIVE


def backend_name() -> str:
    """当前后端名（用于 about / 自检展示）。"""
    return get_backend().name


def reset_backend() -> None:
    """清掉缓存的后端（改环境变量后想立即生效时用；测试也用它）。"""
    global _ACTIVE, _BACKENDS
    _ACTIVE = None
    _BACKENDS = None


# --------------------------------------------------------------------------
# 对外的加解密接口
# --------------------------------------------------------------------------

def _pkcs7_pad(data: bytes) -> bytes:
    pad_len = 16 - (len(data) % 16)
    return data + bytes([pad_len]) * pad_len


def _pkcs7_unpad(data: bytes) -> bytes:
    if not data:
        return data
    pad_len = data[-1]
    if 1 <= pad_len <= 16 and data.endswith(bytes([pad_len]) * pad_len):
        return data[:-pad_len]
    return data


def aes_ecb_encrypt(data: bytes, key: bytes, pad: bool = True) -> bytes:
    """AES-128-ECB 加密（默认 PKCS#7 填充，用于自检构造测试样本）。"""
    if pad:
        data = _pkcs7_pad(data)
    elif len(data) % 16:
        raise ValueError(t('AES-ECB 数据长度必须是 16 的倍数'))
    return get_backend().ecb_encrypt(data, key)


def aes_ecb_decrypt(data: bytes, key: bytes, unpad: bool = True) -> bytes:
    """AES-128-ECB 解密（默认去除 PKCS#7 填充）。

    .ncm 的密钥块本身没有填充（长度恰为 16 的倍数），调用时传 unpad=False；
    元数据块通常有 PKCS#7 填充，但解析时用 JSON 截断兜底。
    """
    if len(data) % 16:
        raise ValueError(t('AES-ECB 数据长度必须是 16 的倍数'))
    out = get_backend().ecb_decrypt(data, key)
    return _pkcs7_unpad(out) if unpad else out


def aes_cbc_encrypt(data: bytes, key: bytes, iv: bytes) -> bytes:
    """AES-128-CBC 加密（PKCS#7 填充）。"""
    return get_backend().cbc_encrypt(_pkcs7_pad(data), key, iv)


def md5_hex(text: str) -> str:
    return hashlib.md5(text.encode("utf-8")).hexdigest()


def _rsa_encrypt(text: str, modulus_hex: str, exponent: int) -> str:
    """网易 weapi 使用的经典 RSA（PKCS#1 v1.5 风格的裸模幂 + 左补齐）。"""
    raw = text[::-1].encode("utf-8")          # 反转后转大整数
    value = int.from_bytes(raw, "big")
    n = int(modulus_hex, 16)
    out = pow(value, exponent, n)
    return format(out, "x").zfill(256)


def weapi_encrypt(payload: Dict[str, Any]) -> Tuple[str, str]:
    """weapi 加密，返回 (params, encSecKey)。"""
    secret = "".join(random.sample("abcdefghijklmnopqrstuvwxyz0123456789", 16))
    first = aes_cbc_encrypt(
        json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8"),
        WEAPI_PRESET_KEY,
        WEAPI_IV,
    )
    # 第一层密文先做 base64，再作为第二层明文（服务端约定）
    second = aes_cbc_encrypt(base64.b64encode(first), secret.encode("ascii"), WEAPI_IV)
    return base64.b64encode(second).decode(), _rsa_encrypt(
        secret, WEAPI_RSA_MODULUS, WEAPI_RSA_EXPONENT
    )


def encode_anon_username(device_id: str) -> str:
    """匿名注册接口的 username 字段（cloudmusic.dll 的设备号编码）。"""
    xor_key = "3go8&$8*3*3h0k(2)2"
    xored = "".join(
        chr(ord(c) ^ ord(xor_key[i % len(xor_key)]))
        for i, c in enumerate(device_id)
    )
    digest = hashlib.md5(xored.encode("utf-8")).digest()
    inner = base64.b64encode(digest).decode()
    return base64.b64encode(f"{device_id} {inner}".encode()).decode()


def selftest_crypto() -> bool:
    """内置自检：S 盒 / AES 向量 / weapi 结构。"""
    assert _AES_SBOX[0] == 0x63 and _AES_SBOX[1] == 0x7c and _AES_SBOX[255] == 0x16
    # NIST AES-128 测试向量
    key = bytes(range(16))
    plain = bytes.fromhex("00112233445566778899aabbccddeeff")
    rk = _aes128_expand_key(key)
    cipher = _aes128_encrypt_block(plain, rk).hex()
    assert cipher == "69c4e0d86a7b0430d8cdb78070b4c55a", cipher
    enc = aes_cbc_encrypt(b"netease", key, bytes(16))
    assert len(enc) == 16
    params, sec = weapi_encrypt({"type": 1})
    assert len(params) > 20 and len(sec) == 256
    # 解密向量：与上面的 NIST 加密结果互为逆运算
    dec = _aes128_decrypt_block(bytes.fromhex(cipher), rk)
    assert dec == plain, dec.hex()
    # 多分组 ECB 向量（NIST SP 800-38A F.1.1 ECB-AES128.Encrypt）
    nist_key = bytes.fromhex("2b7e151628aed2a6abf7158809cf4f3c")
    nist_plain = bytes.fromhex(
        "6bc1bee22e409f96e93d7e117393172a"
        "ae2d8a571e03ac9c9eb76fac45af8e51"
        "30c81c46a35ce411e5fbc1191a0a52ef"
        "f69f2445df4f9b17ad2b417be66c3710")
    nist_cipher = bytes.fromhex(
        "3ad77bb40d7a3660a89ecaf32466ef97"
        "f5d3d58503b9699de785895a96fdbaaf"
        "43b1cd7f598ece23881b00e3ed030688"
        "7b0c785e27e8ad3f8223207104725dd4")
    rk2 = _aes128_expand_key(nist_key)
    got = b"".join(_aes128_encrypt_block(nist_plain[o:o + 16], rk2)
                   for o in range(0, len(nist_plain), 16))
    assert got == nist_cipher, got.hex()
    back = b"".join(_aes128_decrypt_block(nist_cipher[o:o + 16], rk2)
                    for o in range(0, len(nist_cipher), 16))
    assert back == nist_plain, back.hex()
    # 加速后端与纯 Python 后端结果必须完全一致（装了加速包也不能改变密文）
    py = PythonBackend()
    sample = bytes(range(256)) * 3
    for name, backend in _probe_backends().items():
        if name == BACKEND_PYTHON:
            continue
        assert backend.ecb_encrypt(sample, key) == py.ecb_encrypt(sample, key), name
        assert backend.ecb_decrypt(sample, key) == py.ecb_decrypt(sample, key), name
        assert backend.cbc_encrypt(sample, key, bytes(16)) == \
            py.cbc_encrypt(sample, key, bytes(16)), name
    assert aes_ecb_decrypt(aes_ecb_encrypt(b"hello world", key), key) == b"hello world"
    return True
