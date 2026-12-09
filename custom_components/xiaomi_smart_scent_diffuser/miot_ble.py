"""MIoT BLE Spec-v2 client for the Xiaomi Smart Scent Diffuser.

Ported from https://github.com/clairefiorettiythzr6802-eng/xiaomi-diffuser-ble
(MIT, reverse engineered from the Mi Home Android app) with these changes:

* the BLE connection is injected (Home Assistant's Bluetooth stack, so local
  adapters and ESPHome Bluetooth proxies both work) instead of a bare BleakClient
* futures are only resolved by response messages, never by the device's own
  PropertyChanged pushes (their transaction ids can collide with ours)
* the background channel task is cancelled on close
* typed errors, ``logging`` instead of ``print``

Protocol summary:

    login  0x50 + CTR package -> ECDH + HKDF(gatt_ltmk) -> 0x51
    data   AES-CCM, RX key = okm[0:16]  IV = okm[32:36]
                   TX key = okm[16:32] IV = okm[36:40]
    nonce  iv(4) || 00 00 00 00 || counter(2 LE) || roll(2 LE)
    TX     00 00 00 00 01 00  -> RCV_RDY -> 01 00 || counter || ciphertext
    RX     00 00 02 00 || counter || ciphertext
    spec   [u16 0x2000|len][u16 tid][u8 opcode][body]
"""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
import hashlib
import hmac
import logging
import zlib

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.ciphers.aead import AESCCM

_LOGGER = logging.getLogger(__name__)


class DiffuserError(Exception):
    """Base error."""


class DiffuserConnectionError(DiffuserError):
    """The diffuser could not be reached or did not answer."""


class DiffuserAuthError(DiffuserError):
    """The diffuser rejected the login (wrong gatt_ltmk)."""


def _uuid(short: int) -> str:
    return "0000%04x-0000-1000-8000-00805f9b34fb" % short


MCU = _uuid(0x001C)
CMD = _uuid(0x001A)
DAT = _uuid(0x001B)
CH_CTRL = _uuid(0x0010)
CH_AUTH = _uuid(0x0016)

SALT = b"miot-mesh-login-salt"
INFO = b"miot-mesh-login-info"

# channel frame types
_MNG, _CTR, _ACK, _SINGLE_CTR, _SINGLE_ACK, _MNG_ACK = 4, 0, 1, 2, 3, 5

SPEC_VALUE_TYPES = {
    0: "bool",
    1: "uint8",
    2: "int8",
    3: "uint16",
    4: "int16",
    5: "uint32",
    6: "int32",
    7: "uint64",
    8: "int64",
    9: "float",
    10: "string",
}

# (typelen) = value type << 12 | length
TYPELEN_BOOL = 0x0001
TYPELEN_UINT8 = 0x1001
TYPELEN_UINT32 = 0x5004

OPCODE_SET_RESP = 1
OPCODE_GET_RESP = 3
OPCODE_PROPERTY_CHANGED = 4
OPCODE_PROTOCOL_EXCHANGE = 0xF0


def hkdf(ikm: bytes, salt: bytes, info: bytes, length: int) -> bytes:
    """HKDF-SHA256 (extract + expand) as used by the login handshake."""
    prk = hmac.new(salt, ikm, hashlib.sha256).digest()
    okm = b""
    block = b""
    counter = 1
    while len(okm) < length:
        block = hmac.new(prk, block + info + bytes([counter]), hashlib.sha256).digest()
        okm += block
        counter += 1
    return okm[:length]


class Channel:
    """Security-chip channel: MNG negotiation and CTR package stream."""

    def __init__(self, client) -> None:
        self.c = client
        self.q: asyncio.Queue[bytes] = asyncio.Queue()
        self.dmtu = 242
        # Every raw notification is kept so callers can delimit a request/response
        # window by clearing the list.
        self.rxlog: list[bytes] = []
        self._task: asyncio.Task | None = None

    async def start(self) -> None:
        for ch in (CH_CTRL, CH_AUTH):
            await self.c.start_notify(ch, self._on_notify)
        self._task = asyncio.create_task(self._loop())

    async def stop(self) -> None:
        if self._task is not None:
            self._task.cancel()
            try:
                await self._task
            except (asyncio.CancelledError, Exception):  # noqa: BLE001
                pass
            self._task = None

    def _on_notify(self, _sender, data) -> None:
        b = bytes(data)
        _LOGGER.debug("<<< %s", b.hex())
        self.rxlog.append(b)
        self.q.put_nowait(b)

    async def _loop(self) -> None:
        while True:
            b = await self.q.get()
            if len(b) < 4:
                continue
            mtype, pid = b[2], b[3]
            payload = b[4:]
            if mtype == _MNG:
                await self._on_mng(pid, payload)
            elif mtype == _CTR:
                await self._send(bytes([0, 0, _ACK, pid, 1, 1]))

    async def _on_mng(self, pid: int, payload: bytes) -> None:
        if pid == 0:
            dev = payload[1] if len(payload) > 1 else 242
            self.dmtu = min(self.dmtu, dev)
            await self._send(bytes([0, 0, _MNG_ACK, 0, 6, self.dmtu]))
        elif pid == 1:
            n = len(payload) + 2
            size = n if n == self.dmtu else 18
            self.dmtu = size
            await self._send(bytes([0, 0, _MNG_ACK, 1]) + bytes([size]) * (size - 2))

    async def _send(self, data: bytes) -> None:
        _LOGGER.debug(">>> %s", data.hex())
        await self.c.write_gatt_char(CH_AUTH, data, response=False)


ConnectFn = Callable[[], Awaitable[object]]


class Client:
    """One BLE session with the diffuser.

    ``connect_fn`` must return a connected BleakClient-compatible object.
    """

    def __init__(self, connect_fn: ConnectFn, ltmk: bytes) -> None:
        if len(ltmk) != 32:
            raise ValueError("gatt_ltmk must be exactly 32 bytes")
        self._connect_fn = connect_fn
        self.ltmk = ltmk
        self.k: bytes | None = None
        self.roll = 0
        self._cnt = 1
        self._tid = 0x100
        self.pending: dict[int, asyncio.Future] = {}
        self.on_props: Callable[[int, int, int | str], None] | None = None
        self.notify: list[tuple[str, bytes]] = []
        self.c = None
        self.ch: Channel | None = None
        self._tasks: set[asyncio.Task] = set()

    # ------------------------------------------------------------- framing
    @staticmethod
    def _nonce(iv: bytes, cnt: int, roll: int) -> bytes:
        return iv + b"\x00" * 4 + cnt.to_bytes(2, "little") + roll.to_bytes(2, "little")

    def dec_frame(self, frame: bytes):
        cnt = int.from_bytes(frame[0:2], "little")
        pt = AESCCM(self.k[0:16], tag_length=4).decrypt(
            self._nonce(self.k[32:36], cnt, 0), frame[2:], None
        )
        return cnt, pt

    def enc_frame(self, pt: bytes, cnt: int) -> bytes:
        ct = AESCCM(self.k[16:32], tag_length=4).encrypt(
            self._nonce(self.k[36:40], cnt, self.roll), pt, None
        )
        return cnt.to_bytes(2, "little") + ct

    # ------------------------------------------------------------- messages
    @staticmethod
    def pack(tid: int, opcode: int, body: bytes = b"") -> bytes:
        length = 5 + len(body)
        return (
            (0x2000 | length).to_bytes(2, "little")
            + tid.to_bytes(2, "little")
            + bytes([opcode])
            + body
        )

    @staticmethod
    def parse(pt: bytes) -> dict:
        header = int.from_bytes(pt[0:2], "little")
        tid = int.from_bytes(pt[2:4], "little")
        opcode = pt[4]
        body = pt[5:]
        out: dict = {"ver": header >> 12, "tid": tid, "opcode": opcode, "raw": pt.hex()}
        if opcode == OPCODE_PROPERTY_CHANGED and body:
            count, i, props = body[0], 1, []
            while len(props) < count and i + 4 < len(body):
                siid = body[i]
                piid = int.from_bytes(body[i + 1 : i + 3], "little")
                typelen = int.from_bytes(body[i + 3 : i + 5], "little")
                vtype, vlen = (typelen >> 12) & 0xF, typelen & 0xFFF
                value = body[i + 5 : i + 5 + vlen]
                props.append(
                    (
                        siid,
                        piid,
                        SPEC_VALUE_TYPES.get(vtype, vtype),
                        int.from_bytes(value, "little") if 0 < vlen <= 4 else value.hex(),
                    )
                )
                i += 5 + vlen
            out["props"] = props
            out["name"] = "PropertyChanged"
        elif opcode == OPCODE_GET_RESP and body:
            count, i, props = body[0], 1, []
            for _ in range(count):
                siid = body[i]
                piid = int.from_bytes(body[i + 1 : i + 3], "little")
                status = int.from_bytes(body[i + 3 : i + 5], "little")
                i += 5
                if status == 0:
                    typelen = int.from_bytes(body[i : i + 2], "little")
                    vtype, vlen = (typelen >> 12) & 0xF, typelen & 0xFFF
                    value = body[i + 2 : i + 2 + vlen]
                    i += 2 + vlen
                    props.append(
                        (
                            siid,
                            piid,
                            "ok",
                            SPEC_VALUE_TYPES.get(vtype, vtype),
                            int.from_bytes(value, "little") if 0 < vlen <= 4 else value.hex(),
                        )
                    )
                else:
                    props.append((siid, piid, "err code=%d" % status))
            out["props"] = props
            out["name"] = "GetPropertyResp"
        elif opcode == OPCODE_SET_RESP and body:
            count, i, props = body[0], 1, []
            for _ in range(count):
                siid = body[i]
                piid = int.from_bytes(body[i + 1 : i + 3], "little")
                code = int.from_bytes(body[i + 3 : i + 5], "little")
                i += 5
                props.append((siid, piid, "code=%d" % code))
            out["props"] = props
            out["name"] = "SetPropertyResp"
        elif opcode == OPCODE_PROTOCOL_EXCHANGE:
            out["name"] = "ProtocolExchange"
        else:
            out["name"] = "opcode%d" % opcode
        return out

    def get_pkt(self, tid: int, props) -> bytes:
        body = bytes([len(props)]) + b"".join(
            bytes([s]) + p.to_bytes(2, "little") for s, p in props
        )
        return self.pack(tid, 2, body)

    def action_pkt(self, tid: int, siid: int, aiid: int) -> bytes:
        """DoAction (opcode 5) without arguments: siid + aiid + count(0)."""
        return self.pack(tid, 5, bytes([siid, aiid, 0]))

    def set_pkt(self, tid: int, items) -> bytes:
        """items: iterable of (siid, piid, typelen, value_bytes)."""
        items = list(items)
        body = bytes([len(items)])
        for siid, piid, typelen, value in items:
            body += (
                bytes([siid])
                + piid.to_bytes(2, "little")
                + typelen.to_bytes(2, "little")
                + value
            )
        return self.pack(tid, 0, body)

    # -------------------------------------------------------------- callbacks
    def _on_cmd(self, _sender, data) -> None:
        self.notify.append(("CMD", bytes(data)))

    def _on_dat(self, _sender, data) -> None:
        b = bytes(data)
        self.notify.append(("DAT", b))
        if len(b) > 6 and b[:4] == b"\x00\x00\x02\x00":
            task = asyncio.get_running_loop().create_task(
                self.c.write_gatt_char(DAT, bytes([0, 0, 3, 0]), response=False)
            )
            self._tasks.add(task)
            task.add_done_callback(self._tasks.discard)
            try:
                _cnt, pt = self.dec_frame(b[4:])
                info = self.parse(pt)
            except Exception as exc:  # noqa: BLE001
                _LOGGER.debug("decrypt/parse failed: %s", exc)
                return
            if info["opcode"] != OPCODE_PROPERTY_CHANGED:
                future = self.pending.pop(info["tid"], None)
                if future and not future.done():
                    future.set_result(info)
            if self.on_props:
                for prop in info.get("props", []):
                    # PropertyChanged: (siid, piid, type, value)
                    # GetPropertyResp: (siid, piid, "ok", type, value)
                    if info["name"] == "PropertyChanged" or prop[2] == "ok":
                        try:
                            self.on_props(prop[0], prop[1], prop[-1])
                        except Exception:  # noqa: BLE001
                            _LOGGER.exception("on_props callback failed")

    # -------------------------------------------------------------- lifecycle
    async def connect(self) -> None:
        try:
            self.c = await self._connect_fn()
        except Exception as exc:  # noqa: BLE001
            raise DiffuserConnectionError(f"could not connect: {exc}") from exc
        try:
            await self._login()
        except Exception:
            await self.close()
            raise

    async def _login(self) -> None:
        self.ch = Channel(self.c)
        await self.ch.start()
        await self.c.start_notify(DAT, self._on_dat)
        await self.c.start_notify(CMD, self._on_cmd)
        await self.c.start_notify(MCU, lambda _sd, _d: None)

        # 1. MCU information exchange
        for opcode in (bytes([0]), bytes([8, 1, 0]), bytes([3])):
            await self.c.write_gatt_char(MCU, opcode, response=False)
            await asyncio.sleep(0.25)

        # 2. A4 + MNG negotiation
        await self.c.write_gatt_char(CH_CTRL, bytes([0xA4]), response=False)
        await asyncio.sleep(2.2)

        # 3. login request + ECDH public key
        private_key = ec.generate_private_key(ec.SECP256R1())
        public_key = private_key.public_key().public_bytes(
            serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint
        )[1:]
        await self.c.write_gatt_char(CH_CTRL, bytes.fromhex("50000000"), response=False)
        await asyncio.sleep(0.2)

        self.ch.rxlog.clear()
        await self.ch._send(bytes([0, 0, 0, 3, 1, 0]))
        await asyncio.sleep(0.4)
        await self.ch._send((1).to_bytes(2, "little") + public_key)
        await asyncio.sleep(0.9)

        device_key = None
        for b in self.ch.rxlog:
            if len(b) >= 68 and b[2] == 2 and b[3] == 3:
                device_key = b[4:68]
        if device_key is None:
            raise DiffuserConnectionError("device public key not received")
        await self.ch._send(bytes([0, 0, 3, 0]))
        await asyncio.sleep(0.25)

        # 4. derive session key and send the login proof
        shared = private_key.exchange(
            ec.ECDH(),
            ec.EllipticCurvePublicKey.from_encoded_point(
                ec.SECP256R1(), b"\x04" + device_key
            ),
        )
        self.k = hkdf(shared + self.ltmk, SALT, INFO, 64)
        proof = AESCCM(self.k[16:32], tag_length=4).encrypt(
            bytes(range(0x10, 0x1C)), zlib.crc32(device_key).to_bytes(4, "little"), None
        )

        self.ch.rxlog.clear()
        await self.ch._send(bytes([0, 0, 0, 5, 1, 0]))
        await asyncio.sleep(0.35)
        await self.ch._send((1).to_bytes(2, "little") + proof)

        ok = False
        for _ in range(100):
            await asyncio.sleep(0.01)
            for b in self.ch.rxlog:
                if b[:1] == b"\x51":
                    ok = True
                if b[:1] == b"\x52":
                    raise DiffuserAuthError("login rejected by the diffuser (wrong key?)")
            if ok:
                break
        if not ok:
            raise DiffuserConnectionError("login timed out")

        # 5. The F0 protocol exchange has to happen immediately after login
        future: asyncio.Future = asyncio.get_running_loop().create_future()
        self.pending[1] = future
        await self._send_packet(self.pack(1, OPCODE_PROTOCOL_EXCHANGE), 0)
        try:
            await asyncio.wait_for(future, 2.0)
        except asyncio.TimeoutError:
            _LOGGER.debug("F0 exchange got no response")
            self.pending.pop(1, None)

    async def _send_packet(self, packet: bytes, cnt: int) -> None:
        start = len(self.notify)
        await self.c.write_gatt_char(CMD, bytes([0, 0, 0, 0, 1, 0]), response=False)
        deadline = asyncio.get_running_loop().time() + 1.0
        while asyncio.get_running_loop().time() < deadline:
            await asyncio.sleep(0.005)
            if any(
                x[0] == "CMD" and x[1][:4] == b"\x00\x00\x01\x01"
                for x in self.notify[start:]
            ):
                break
        await self.c.write_gatt_char(
            CMD, b"\x01\x00" + self.enc_frame(packet, cnt), response=False
        )

    async def request(self, build: Callable[[int], bytes], timeout: float = 3.0) -> dict:
        """Send ``build(tid)`` and wait for the response with that tid."""
        tid = self._tid
        self._tid = 0x100 + (self._tid - 0x100 + 1) % 0x6000
        cnt = self._cnt
        self._cnt = (self._cnt + 1) % 0x8000 or 1
        future: asyncio.Future = asyncio.get_running_loop().create_future()
        self.pending[tid] = future
        try:
            await self._send_packet(build(tid), cnt)
            return await asyncio.wait_for(future, timeout)
        except asyncio.TimeoutError as exc:
            raise DiffuserConnectionError("no response from the diffuser") from exc
        finally:
            self.pending.pop(tid, None)

    # --------------------------------------------------------------- helpers
    async def get_props(self, props) -> dict[tuple[int, int], int | str]:
        """Read (siid, piid) pairs; returns {(siid, piid): value}."""
        resp = await self.request(lambda tid: self.get_pkt(tid, props))
        return {
            (p[0], p[1]): p[-1]
            for p in resp.get("props", [])
            if len(p) == 5 and p[2] == "ok"
        }

    async def set_props(self, items) -> None:
        """Write (siid, piid, typelen, value_bytes); raises on a non-zero code."""
        items = list(items)
        resp = await self.request(lambda tid: self.set_pkt(tid, items))
        for prop in resp.get("props", []):
            if prop[-1] != "code=0":
                raise DiffuserError(f"write rejected: {prop}")

    async def do_action(self, siid: int, aiid: int) -> None:
        """Run a MIoT action; any DoActionResp (opcode 6) counts as accepted."""
        resp = await self.request(lambda tid: self.action_pkt(tid, siid, aiid))
        _LOGGER.debug("action %s.%s response: %s", siid, aiid, resp.get("raw"))

    async def close(self) -> None:
        for task in list(self._tasks):
            task.cancel()
        if self.ch is not None:
            await self.ch.stop()
            self.ch = None
        if self.c is not None:
            try:
                await self.c.disconnect()
            except Exception:  # noqa: BLE001
                _LOGGER.debug("disconnect failed", exc_info=True)
            self.c = None
