#!/usr/bin/env python3
# -*- coding: utf-8 -*-
from __future__ import annotations

import base64
import hashlib
import json
import random
from typing import Any, Dict, List, Tuple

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


def _aes128_encrypt_block(block: bytes, round_keys: List[List[int]]) -> bytes:
    """加密一个 16 字节分组。"""
    state = list(block)
    rk = round_keys[0]
    for i in range(16):
        state[i] ^= rk[i]

    for rnd in range(1, 10):
        # SubBytes
        for i in range(16):
            state[i] = _AES_SBOX[state[i]]
        # ShiftRows: 第 r 行左移 r 位（列主序布局）
        state = [
            state[0], state[5], state[10], state[15],
            state[4], state[9], state[14], state[3],
            state[8], state[13], state[2], state[7],
            state[12], state[1], state[6], state[11],
        ]
        # MixColumns
        for c in range(4):
            a0, a1, a2, a3 = state[c * 4:c * 4 + 4]
            state[c * 4 + 0] = _gf_mul(a0, 2) ^ _gf_mul(a1, 3) ^ a2 ^ a3
            state[c * 4 + 1] = a0 ^ _gf_mul(a1, 2) ^ _gf_mul(a2, 3) ^ a3
            state[c * 4 + 2] = a0 ^ a1 ^ _gf_mul(a2, 2) ^ _gf_mul(a3, 3)
            state[c * 4 + 3] = _gf_mul(a0, 3) ^ a1 ^ a2 ^ _gf_mul(a3, 2)
        # AddRoundKey
        rk = round_keys[rnd]
        for i in range(16):
            state[i] ^= rk[i]

    # 最后一轮：无 MixColumns
    for i in range(16):
        state[i] = _AES_SBOX[state[i]]
    state = [
        state[0], state[5], state[10], state[15],
        state[4], state[9], state[14], state[3],
        state[8], state[13], state[2], state[7],
        state[12], state[1], state[6], state[11],
    ]
    rk = round_keys[10]
    for i in range(16):
        state[i] ^= rk[i]
    return bytes(state)


def _aes128_decrypt_block(block: bytes, round_keys: List[List[int]]) -> bytes:
    """解密一个 16 字节分组（AES-128 逆变换）。"""
    state = list(block)
    rk = round_keys[10]
    for i in range(16):
        state[i] ^= rk[i]

    for rnd in range(9, 0, -1):
        # InvShiftRows：第 r 行右移 r 位
        state = [
            state[0], state[13], state[10], state[7],
            state[4], state[1], state[14], state[11],
            state[8], state[5], state[2], state[15],
            state[12], state[9], state[6], state[3],
        ]
        # InvSubBytes
        for i in range(16):
            state[i] = _AES_INV_SBOX[state[i]]
        # AddRoundKey
        rk = round_keys[rnd]
        for i in range(16):
            state[i] ^= rk[i]
        # InvMixColumns
        for c in range(4):
            a0, a1, a2, a3 = state[c * 4:c * 4 + 4]
            state[c * 4 + 0] = (_gf_mul(a0, 14) ^ _gf_mul(a1, 11)
                                ^ _gf_mul(a2, 13) ^ _gf_mul(a3, 9))
            state[c * 4 + 1] = (_gf_mul(a0, 9) ^ _gf_mul(a1, 14)
                                ^ _gf_mul(a2, 11) ^ _gf_mul(a3, 13))
            state[c * 4 + 2] = (_gf_mul(a0, 13) ^ _gf_mul(a1, 9)
                                ^ _gf_mul(a2, 14) ^ _gf_mul(a3, 11))
            state[c * 4 + 3] = (_gf_mul(a0, 11) ^ _gf_mul(a1, 13)
                                ^ _gf_mul(a2, 9) ^ _gf_mul(a3, 14))

    # 最后一轮：InvShiftRows + InvSubBytes + AddRoundKey
    state = [
        state[0], state[13], state[10], state[7],
        state[4], state[1], state[14], state[11],
        state[8], state[5], state[2], state[15],
        state[12], state[9], state[6], state[3],
    ]
    for i in range(16):
        state[i] = _AES_INV_SBOX[state[i]]
    rk = round_keys[0]
    for i in range(16):
        state[i] ^= rk[i]
    return bytes(state)


def aes_ecb_encrypt(data: bytes, key: bytes, pad: bool = True) -> bytes:
    """AES-128-ECB 加密（默认 PKCS#7 填充，用于自检构造测试样本）。"""
    if pad:
        pad_len = 16 - (len(data) % 16)
        data = data + bytes([pad_len]) * pad_len
    elif len(data) % 16:
        raise ValueError(t('AES-ECB 数据长度必须是 16 的倍数'))
    round_keys = _aes128_expand_key(key)
    return b"".join(
        _aes128_encrypt_block(data[off:off + 16], round_keys)
        for off in range(0, len(data), 16)
    )


def aes_ecb_decrypt(data: bytes, key: bytes, unpad: bool = True) -> bytes:
    """AES-128-ECB 解密（默认去除 PKCS#7 填充）。

    .ncm 的密钥块本身没有填充（长度恰为 16 的倍数），调用时传 unpad=False；
    元数据块通常有 PKCS#7 填充，但解析时用 JSON 截断兜底。
    """
    if len(data) % 16:
        raise ValueError(t('AES-ECB 数据长度必须是 16 的倍数'))
    round_keys = _aes128_expand_key(key)
    out = b"".join(
        _aes128_decrypt_block(data[off:off + 16], round_keys)
        for off in range(0, len(data), 16)
    )
    if unpad and out:
        pad_len = out[-1]
        if 1 <= pad_len <= 16 and out.endswith(bytes([pad_len]) * pad_len):
            out = out[:-pad_len]
    return out


def aes_cbc_encrypt(data: bytes, key: bytes, iv: bytes) -> bytes:
    """AES-128-CBC 加密（PKCS#7 填充）。"""
    pad_len = 16 - (len(data) % 16)
    data = data + bytes([pad_len]) * pad_len
    round_keys = _aes128_expand_key(key)
    out = bytearray()
    prev = iv
    for off in range(0, len(data), 16):
        block = bytes(a ^ b for a, b in zip(data[off:off + 16], prev))
        enc = _aes128_encrypt_block(block, round_keys)
        out.extend(enc)
        prev = enc
    return bytes(out)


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
    return True
