"""Protocol client tests against the fake device (no hardware, no Home Assistant)."""

from __future__ import annotations

import asyncio

import pytest

from custom_components.xiaomi_smart_scent_diffuser import miot_ble
from custom_components.xiaomi_smart_scent_diffuser.miot_ble import (
    Client,
    DiffuserAuthError,
    DiffuserConnectionError,
    DiffuserError,
)

from .fake_device import FakeBleak

KEY = bytes(range(32))


@pytest.fixture(autouse=True)
def fast_sleep(monkeypatch):
    """Skip the protocol's real-time pauses."""
    real = asyncio.sleep

    async def quick(_delay, *a, **k):
        await real(0)

    monkeypatch.setattr(miot_ble.asyncio, "sleep", quick)


def make_client(fake: FakeBleak) -> Client:
    async def connect():
        return fake

    return Client(connect, KEY)


def test_parse_captured_messages():
    """Plaintext spec messages as seen from a real unit."""
    msg = Client.parse(bytes.fromhex("0c2001000401020200011000"))
    assert msg["name"] == "PropertyChanged"
    assert msg["props"] == [(2, 2, "uint8", 0)]
    msg = Client.parse(bytes.fromhex("0e2004720301030200000001103c"))
    assert msg["name"] == "GetPropertyResp"
    assert msg["props"] == [(3, 2, "ok", "uint8", 60)]
    msg = Client.parse(bytes.fromhex("0b20037201010302000000"))
    assert msg["name"] == "SetPropertyResp"
    assert msg["props"] == [(3, 2, "code=0")]


def test_key_length_checked():
    with pytest.raises(ValueError):
        Client(lambda: None, b"short")


async def test_login_read_and_write():
    fake = FakeBleak(KEY)
    client = make_client(fake)
    await client.connect()
    state = await client.get_props([(2, 2), (3, 1), (3, 2), (3, 3), (5, 1)])
    assert state == {(2, 2): 0, (3, 1): 0, (3, 2): 35, (3, 3): 0xF1D9DA, (5, 1): 90}

    await client.set_props([(2, 2, miot_ble.TYPELEN_BOOL, b"\x01")])
    await client.set_props([(3, 2, miot_ble.TYPELEN_UINT8, bytes([60]))])
    state = await client.get_props([(2, 2), (3, 2)])
    assert state == {(2, 2): 1, (3, 2): 60}

    await client.close()
    assert fake.connected is False


async def test_wrong_key_is_rejected_and_disconnects():
    fake = FakeBleak(bytes(32))  # device holds a different key
    client = make_client(fake)
    with pytest.raises(DiffuserAuthError):
        await client.connect()
    assert fake.connected is False


async def test_connection_failure_is_typed():
    async def boom():
        raise OSError("no adapter")

    with pytest.raises(DiffuserConnectionError):
        await Client(boom, KEY).connect()


async def test_unknown_property_is_skipped():
    fake = FakeBleak(KEY)
    client = make_client(fake)
    await client.connect()
    assert await client.get_props([(9, 9)]) == {}
    await client.close()


async def test_push_messages_do_not_answer_requests():
    """A PropertyChanged with the same tid must not resolve a pending request."""
    fake = FakeBleak(KEY)
    client = make_client(fake)
    await client.connect()
    seen = []
    client.on_props = lambda s, p, v: seen.append((s, p, v))
    fut = asyncio.get_running_loop().create_future()
    client.pending[0x555] = fut
    push = Client.pack(0x555, 4, bytes([1, 2]) + (2).to_bytes(2, "little") + (0x1001).to_bytes(2, "little") + b"\x01")
    # deliver as if the device had pushed it
    client.dec_frame = lambda frame: (1, push)
    client._on_dat(None, bytearray(b"\x00\x00\x02\x00" + b"\x01\x00" + b"x" * 8))
    await asyncio.sleep(0)
    assert not fut.done()
    assert seen == [(2, 2, 1)]
    await client.close()


async def test_error_on_rejected_write():
    fake = FakeBleak(KEY)
    client = make_client(fake)
    await client.connect()

    orig = fake._handle

    def reject(pt, info):
        if info["opcode"] == 0:
            return Client.pack(info["tid"], 1, bytes([1, 2]) + (2).to_bytes(2, "little") + (0xFFFB).to_bytes(2, "little"))
        return orig(pt, info)

    fake._handle = reject
    with pytest.raises(DiffuserError):
        await client.set_props([(2, 2, miot_ble.TYPELEN_BOOL, b"\x01")])
    await client.close()
