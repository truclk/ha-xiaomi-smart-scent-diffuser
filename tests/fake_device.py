"""A fake diffuser that speaks the device side of the MIoT BLE protocol.

It does the real ECDH + HKDF login and AES-CCM framing, so the tests exercise the
whole client (login, framing, request/response, state parsing) without hardware.
"""

from __future__ import annotations

import asyncio
import zlib

from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.ciphers.aead import AESCCM

from custom_components.xiaomi_smart_scent_diffuser.miot_ble import (
    CH_AUTH,
    CH_CTRL,
    CMD,
    DAT,
    INFO,
    SALT,
    Client,
    hkdf,
)

TYPELENS = {  # (siid, piid) -> typelen used in replies
    (2, 2): 0x0001,
    (3, 1): 0x0001,
    (3, 2): 0x1001,
    (3, 3): 0x5004,
    (5, 1): 0x1001,
}


class FakeBleak:
    """BleakClient-like object backed by a simulated diffuser."""

    def __init__(self, ltmk: bytes, state: dict | None = None) -> None:
        self.ltmk = ltmk
        self.state = {(2, 2): 0, (3, 1): 0, (3, 2): 35, (3, 3): 0xF1D9DA, (5, 1): 90}
        if state:
            self.state.update(state)
        self.callbacks: dict[str, object] = {}
        self.written: list[tuple[str, bytes]] = []
        self.connected = True
        self._priv = ec.generate_private_key(ec.SECP256R1())
        self._k: bytes | None = None
        self._client_pub: bytes | None = None
        self._dev_pub = self._priv.public_key().public_bytes(
            __import__("cryptography.hazmat.primitives.serialization", fromlist=["x"]).Encoding.X962,
            __import__("cryptography.hazmat.primitives.serialization", fromlist=["x"]).PublicFormat.UncompressedPoint,
        )[1:]
        self._cnt = 0

    async def start_notify(self, char: str, callback) -> None:
        self.callbacks[char] = callback

    async def disconnect(self) -> None:
        self.connected = False

    def _notify(self, char: str, data: bytes) -> None:
        asyncio.get_running_loop().call_soon(self.callbacks[char], None, bytearray(data))

    async def write_gatt_char(self, char: str, data: bytes, response: bool = False) -> None:
        self.written.append((char, bytes(data)))
        if char == CH_AUTH:
            self._on_auth(bytes(data))
        elif char == CMD:
            self._on_cmd(bytes(data))

    # ----------------------------------------------------------- login side
    def _on_auth(self, data: bytes) -> None:
        if len(data) == 2 + 64 and data[:2] == b"\x01\x00" and self._client_pub is None:
            self._client_pub = data[2:]
            self._notify(CH_AUTH, bytes([0, 0, 2, 3]) + self._dev_pub)
        elif len(data) > 2 and data[:2] == b"\x01\x00" and self._client_pub is not None and self._k is None:
            proof = data[2:]
            shared = self._priv.exchange(
                ec.ECDH(),
                ec.EllipticCurvePublicKey.from_encoded_point(
                    ec.SECP256R1(), b"\x04" + self._client_pub
                ),
            )
            k = hkdf(shared + self.ltmk, SALT, INFO, 64)
            try:
                crc = AESCCM(k[16:32], tag_length=4).decrypt(bytes(range(0x10, 0x1C)), proof, None)
                ok = crc == zlib.crc32(self._dev_pub).to_bytes(4, "little")
            except Exception:  # noqa: BLE001 - wrong key
                ok = False
            if ok:
                self._k = k
                self._notify(CH_CTRL, b"\x51")
            else:
                self._notify(CH_CTRL, b"\x52")

    # ------------------------------------------------------------ data side
    def _on_cmd(self, data: bytes) -> None:
        if data == bytes([0, 0, 0, 0, 1, 0]):
            self._notify(CMD, bytes([0, 0, 1, 1]))
            return
        if data[:2] != b"\x01\x00" or self._k is None:
            return
        cnt = int.from_bytes(data[2:4], "little")
        pt = AESCCM(self._k[16:32], tag_length=4).decrypt(
            Client._nonce(self._k[36:40], cnt, 0), data[4:], None
        )
        info = Client.parse(pt)
        reply = self._handle(pt, info)
        if reply is not None:
            self._cnt += 1
            ct = AESCCM(self._k[0:16], tag_length=4).encrypt(
                Client._nonce(self._k[32:36], self._cnt, 0), reply, None
            )
            self._notify(DAT, b"\x00\x00\x02\x00" + self._cnt.to_bytes(2, "little") + ct)

    def _handle(self, pt: bytes, info: dict) -> bytes | None:
        tid, opcode, body = info["tid"], info["opcode"], pt[5:]
        if opcode == 0xF0:
            return Client.pack(tid, 0xF0)
        if opcode == 2:  # get
            out = bytes([body[0]])
            i = 1
            for _ in range(body[0]):
                siid, piid = body[i], int.from_bytes(body[i + 1 : i + 3], "little")
                i += 3
                key = (siid, piid)
                if key in self.state:
                    tl = TYPELENS[key]
                    out += (
                        bytes([siid]) + piid.to_bytes(2, "little") + b"\x00\x00"
                        + tl.to_bytes(2, "little")
                        + int(self.state[key]).to_bytes(tl & 0xFFF, "little")
                    )
                else:
                    out += bytes([siid]) + piid.to_bytes(2, "little") + (0xFFFF).to_bytes(2, "little")
            return Client.pack(tid, 3, out)
        if opcode == 0:  # set
            out = bytes([body[0]])
            i = 1
            for _ in range(body[0]):
                siid, piid = body[i], int.from_bytes(body[i + 1 : i + 3], "little")
                typelen = int.from_bytes(body[i + 3 : i + 5], "little")
                n = typelen & 0xFFF
                value = int.from_bytes(body[i + 5 : i + 5 + n], "little")
                i += 5 + n
                self.state[(siid, piid)] = value
                out += bytes([siid]) + piid.to_bytes(2, "little") + b"\x00\x00"
            return Client.pack(tid, 1, out)
        return None
