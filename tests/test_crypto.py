#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""AES / weapi 加密测试。

覆盖三件事：

* **正确性** —— NIST SP 800-38A 的 ECB / CBC 官方向量；
* **后端一致性** —— 可选的 C 加速后端（cryptography / pycryptodome）
  与纯 Python 实现必须产出**逐字节相同**的密文；
* **weapi** —— 网易云接口的 RSA + AES 双层封装能不能原样解回原文。

向量取值说明：ECB 向量是 NIST SP 800-38A F.1.1 的四个分组，
CBC 向量是 F.2.1 的整条消息（IV = ``000102...0f``，**密文依赖前一块**，
所以必须整段加密，不能逐块验）。两组期望值都用 OpenSSL 交叉核对过::

    openssl enc -aes-128-ecb -K 2b7e...f3c -nopad
    openssl enc -aes-128-cbc -K 2b7e...f3c -iv 000102...0e0f -nopad
"""
from __future__ import annotations

import base64
import json

import pytest

from ncm_player import crypto

# --------------------------------------------------------------------------
# 测试向量
# --------------------------------------------------------------------------

#: FIPS-197 附录 C.1 / C.3 的密钥
FIPS_KEY = bytes.fromhex("000102030405060708090a0b0c0d0e0f")

#: SP 800-38A 的密钥与 IV
SP80038A_KEY = bytes.fromhex("2b7e151628aed2a6abf7158809cf4f3c")
SP80038A_IV = bytes.fromhex("000102030405060708090a0b0c0d0e0f")

AES128_PLAIN = bytes.fromhex("00112233445566778899aabbccddeeff")
AES128_CIPHER = bytes.fromhex("69c4e0d86a7b0430d8cdb78070b4c55a")

#: SP 800-38A F.1.1 ECB-AES128.Encrypt：四个分组
ECB_VECTORS = [
    (bytes.fromhex("6bc1bee22e409f96e93d7e117393172a"),
     bytes.fromhex("3ad77bb40d7a3660a89ecaf32466ef97")),
    (bytes.fromhex("ae2d8a571e03ac9c9eb76fac45af8e51"),
     bytes.fromhex("f5d3d58503b9699de785895a96fdbaaf")),
    (bytes.fromhex("30c81c46a35ce411e5fbc1191a0a52ef"),
     bytes.fromhex("43b1cd7f598ece23881b00e3ed030688")),
    (bytes.fromhex("f69f2445df4f9b17ad2b417be66c3710"),
     bytes.fromhex("7b0c785e27e8ad3f8223207104725dd4")),
]

#: SP 800-38A F.2.1 CBC-AES128.Encrypt：整条四分组消息
CBC_PLAIN = bytes.fromhex(
    "6bc1bee22e409f96e93d7e117393172a"
    "ae2d8a571e03ac9c9eb76fac45af8e51"
    "30c81c46a35ce411e5fbc1191a0a52ef"
    "f69f2445df4f9b17ad2b417be66c3710")
CBC_CIPHER = bytes.fromhex(
    "7649abac8119b246cee98e9b12e9197d"
    "5086cb9b507219ee95db113a917678b2"
    "73bed6b8e3c1743b7116e69e22229516"
    "3ff1caa1681fac09120eca307586e1a7")


def _unpad(data: bytes) -> bytes:
    """去掉 PKCS#7 填充。"""
    if not data:
        return data
    pad = data[-1]
    if 1 <= pad <= 16 and data.endswith(bytes([pad]) * pad):
        return data[:-pad]
    return data


def _cbc_decrypt(data: bytes, key: bytes, iv: bytes, unpad: bool = True) -> bytes:
    """测试用的 CBC 解密（模块只导出 CBC 加密，解密这里自己拼）。"""
    out = bytearray()
    prev = iv
    for off in range(0, len(data), 16):
        block = data[off:off + 16]
        plain = crypto.aes_ecb_decrypt(block, key, unpad=False)
        out.extend(bytes(a ^ b for a, b in zip(plain, prev)))
        prev = block
    raw = bytes(out)
    return _unpad(raw) if unpad else raw


# --------------------------------------------------------------------------
# 基本正确性
# --------------------------------------------------------------------------

def test_expand_key_length():
    keys = crypto._aes128_expand_key(FIPS_KEY)
    assert len(keys) == 11                       # 10 轮 + 初始轮密钥
    assert all(len(k) == 16 for k in keys)


def test_encrypt_block_nist_vector():
    keys = crypto._aes128_expand_key(FIPS_KEY)
    assert crypto._aes128_encrypt_block(AES128_PLAIN, keys) == AES128_CIPHER


def test_decrypt_block_nist_vector():
    keys = crypto._aes128_expand_key(FIPS_KEY)
    assert crypto._aes128_decrypt_block(AES128_CIPHER, keys) == AES128_PLAIN


def test_encrypt_decrypt_roundtrip():
    keys = crypto._aes128_expand_key(FIPS_KEY)
    block = b"SharkWave-roundt"                  # 恰好 16 字节
    assert crypto._aes128_decrypt_block(
        crypto._aes128_encrypt_block(block, keys), keys) == block


# --------------------------------------------------------------------------
# ECB / CBC
# --------------------------------------------------------------------------

@pytest.mark.parametrize("plain,cipher", ECB_VECTORS)
def test_python_backend_ecb_vectors(plain, cipher):
    """纯 Python T 查表实现必须逐字节吻合 NIST 向量。"""
    pure = crypto.PythonBackend()
    assert pure.ecb_encrypt(plain, SP80038A_KEY) == cipher
    assert pure.ecb_decrypt(cipher, SP80038A_KEY) == plain


@pytest.mark.parametrize("plain,cipher", ECB_VECTORS)
def test_active_backend_ecb_vectors(plain, cipher):
    """当前生效的后端（含可选的 C 加速后端）也必须吻合。"""
    backend = crypto.get_backend()
    assert backend.ecb_encrypt(plain, SP80038A_KEY) == cipher
    assert backend.ecb_decrypt(cipher, SP80038A_KEY) == plain


def test_cbc_vector():
    backend = crypto.get_backend()
    assert backend.cbc_encrypt(CBC_PLAIN, SP80038A_KEY, SP80038A_IV) == CBC_CIPHER


def test_cbc_decrypt_vector():
    assert _cbc_decrypt(CBC_CIPHER, SP80038A_KEY, SP80038A_IV) == CBC_PLAIN


def test_aes_ecb_padding_roundtrip():
    data = b"x" * 33                        # 非 16 倍数，触发 PKCS#7 填充
    enc = crypto.aes_ecb_encrypt(data, FIPS_KEY)
    assert len(enc) % 16 == 0
    assert len(enc) == 48
    assert crypto.aes_ecb_decrypt(enc, FIPS_KEY) == data


def test_aes_ecb_no_padding_keeps_length():
    data = b"y" * 32
    enc = crypto.aes_ecb_encrypt(data, FIPS_KEY, pad=False)
    assert len(enc) == 32


def test_aes_ecb_rejects_misaligned_when_unpadded():
    with pytest.raises(ValueError):
        crypto.aes_ecb_encrypt(b"short", FIPS_KEY, pad=False)


def test_aes_cbc_encrypt_pads():
    enc = crypto.aes_cbc_encrypt(b"z" * 16, FIPS_KEY, bytes(16))
    assert len(enc) == 32                    # 16 字节明文 + 1 个整块填充


# --------------------------------------------------------------------------
# 后端
# --------------------------------------------------------------------------

def test_backend_env_var_is_documented():
    assert crypto.BACKEND_ENV == "NCM_CRYPTO_BACKEND"


def test_available_backends_includes_python():
    assert "python" in crypto.available_backends()


@pytest.mark.parametrize("backend", [b for b in crypto.available_backends()
                                     if b != "python"])
def test_backend_matches_python_implementation(backend, monkeypatch):
    """加速后端与纯 Python 实现必须产出完全相同的密文。"""
    monkeypatch.setenv(crypto.BACKEND_ENV, backend)
    crypto.reset_backend()
    try:
        assert crypto.backend_name() == backend
        data = (b"SharkWave backend parity check!" * 2)[:32]   # 32 字节
        pure = crypto.PythonBackend()
        assert crypto.get_backend().ecb_encrypt(data, FIPS_KEY) == \
            pure.ecb_encrypt(data, FIPS_KEY)
        assert crypto.get_backend().ecb_decrypt(
            pure.ecb_encrypt(data, FIPS_KEY), FIPS_KEY) == data
        assert crypto.get_backend().cbc_encrypt(data, FIPS_KEY, bytes(16)) == \
            pure.cbc_encrypt(data, FIPS_KEY, bytes(16))
    finally:
        crypto.reset_backend()


def test_unknown_backend_falls_back(monkeypatch):
    monkeypatch.setenv(crypto.BACKEND_ENV, "no-such-backend")
    crypto.reset_backend()
    try:
        assert crypto.backend_name() in crypto.available_backends()
    finally:
        crypto.reset_backend()


def test_reset_backend_restores_default(monkeypatch):
    monkeypatch.setenv(crypto.BACKEND_ENV, "python")
    crypto.reset_backend()
    assert crypto.backend_name() == "python"
    monkeypatch.delenv(crypto.BACKEND_ENV)
    crypto.reset_backend()
    assert crypto.backend_name() in crypto.available_backends()


def test_backend_auto_prefers_accelerated():
    """auto 模式应当优先选加速后端（如果装了的话）。"""
    crypto.reset_backend()
    backends = crypto.available_backends()
    expected = "cryptography" if "cryptography" in backends else (
        "pycryptodome" if "pycryptodome" in backends else "python")
    assert crypto.backend_name() == expected


# --------------------------------------------------------------------------
# weapi
# --------------------------------------------------------------------------

def test_weapi_encrypt_returns_two_strings():
    params, sec_key = crypto.weapi_encrypt({"a": 1})
    assert isinstance(params, str) and params
    assert isinstance(sec_key, str) and sec_key


def test_weapi_roundtrip(monkeypatch):
    """固定随机 secret，把 weapi 的两层加密原样解回来。"""
    secret = "0123456789abcdef"
    monkeypatch.setattr(crypto.random, "sample",
                        lambda seq, k: list(secret)[:k])

    payload = {"type": 1, "id": "123", "name": "中文也要能过"}
    params, sec_key = crypto.weapi_encrypt(payload)

    # 第二层：用 secret 解出第一层的 base64
    second = base64.b64decode(params)
    first_b64 = _cbc_decrypt(second, secret.encode("ascii"), crypto.WEAPI_IV)
    # 第一层：用预置密钥解出原始 JSON
    plain = _cbc_decrypt(base64.b64decode(first_b64),
                         crypto.WEAPI_PRESET_KEY, crypto.WEAPI_IV)
    assert json.loads(plain.decode("utf-8")) == payload

    # secKey 就是 secret 的 RSA 密文
    assert sec_key == crypto._rsa_encrypt(
        secret, crypto.WEAPI_RSA_MODULUS, crypto.WEAPI_RSA_EXPONENT)


def test_weapi_uses_fresh_secret_each_call(monkeypatch):
    """两次调用应当各自抽一次随机 secret（不能被缓存）。"""
    calls = []

    def fake_sample(seq, k):
        calls.append(1)
        return list("abcdefghijklmnopqrstuvwxyz0123456789")[:k]

    monkeypatch.setattr(crypto.random, "sample", fake_sample)
    crypto.weapi_encrypt({"a": 1})
    crypto.weapi_encrypt({"a": 1})
    assert len(calls) == 2


def test_md5_hex():
    assert crypto.md5_hex("") == "d41d8cd98f00b204e9800998ecf8427e"
    assert crypto.md5_hex("abc") == "900150983cd24fb0d6963f7d28e17f72"


def test_encode_anon_username_is_stable():
    a = crypto.encode_anon_username("device-123")
    b = crypto.encode_anon_username("device-123")
    assert a == b and a


def test_selftest_crypto_passes():
    assert crypto.selftest_crypto() is True
