# SPDX-License-Identifier: Apache-2.0
# Copyright (c) 2026 Junbo Zheng

import platform

import pytest
import serial

from uartrelay import __version__
from uartrelay.core import (
    CLOSED,
    OP_CLOSE,
    OP_OPEN,
    OP_QUERY,
    OPEN,
    Relay,
    RelayError,
    default_device,
    frame,
    parse_state,
)


def test_version():
    assert __version__ == "0.0.2"


@pytest.mark.parametrize(
    ("system", "glob_result", "expected"),
    [
        ("Linux", [], "/dev/ttyUSB0"),
        ("Darwin", ["/dev/tty.usbserial-1420"], "/dev/tty.usbserial-1420"),
        ("Darwin", [], "/dev/tty.usbserial"),
        ("Windows", [], "COM3"),
    ],
)
def test_default_device_per_platform(monkeypatch, system, glob_result, expected):
    monkeypatch.setattr(platform, "system", lambda: system)
    monkeypatch.setattr("uartrelay.core.glob.glob", lambda pattern: glob_result)
    assert default_device() == expected


@pytest.mark.parametrize(
    ("addr", "op", "expected"),
    [
        (0x01, OP_OPEN, [0xA0, 0x01, 0x01, 0xA2]),
        (0x01, OP_CLOSE, [0xA0, 0x01, 0x00, 0xA1]),
        (0x02, OP_QUERY, [0xA0, 0x02, 0x05, 0xA7]),
    ],
)
def test_frame_checksum_is_byte_sum_mod_256(addr, op, expected):
    assert frame(addr, op) == expected


@pytest.mark.parametrize(
    ("data", "addr", "expected"),
    [
        (bytes([0xA0, 0x01, 0x00, 0xA1]), 0x01, CLOSED),
        (bytes([0xA0, 0x01, 0x01, 0xA2]), 0x01, OPEN),
        (bytes([0xA0, 0x02, 0x01, 0xA3]), 0x01, None),  # other channel
        (bytes([0xA0, 0x01, 0x01, 0xFF]), 0x01, None),  # bad checksum
        (bytes([0xA0, 0x01, 0x01]), 0x01, None),  # too short
        (b"", 0x01, None),  # no reply
    ],
)
def test_parse_state(data, addr, expected):
    assert parse_state(data, addr) == expected


class FakePort:
    """Stands in for a serial port: records the frames written and replays a reply."""

    reply = b""
    written: list[bytes] = []

    def __init__(self, *args, **kwargs) -> None:
        pass

    def __enter__(self):
        return self

    def __exit__(self, *exc) -> None:
        pass

    def reset_input_buffer(self) -> None:
        pass

    def write(self, data: bytes) -> None:
        FakePort.written.append(data)

    def read(self, size: int) -> bytes:
        # Only the query frame is answered, as on the real module.
        if not FakePort.reply or FakePort.written[-1][2] != OP_QUERY:
            return b""
        data, FakePort.reply = FakePort.reply[:size], FakePort.reply[size:]
        return data


@pytest.fixture
def fake_port(monkeypatch):
    FakePort.reply = b""
    FakePort.written = []
    relay = Relay(device="/dev/ttyUSB0")
    relay.serial = FakePort
    monkeypatch.setattr("uartrelay.core.time.sleep", lambda s: None)
    monkeypatch.setattr("uartrelay.core.REPLY_WAIT_S", 0.01)
    return relay


def test_query_sends_the_query_frame_and_reads_the_reply(fake_port):
    FakePort.reply = bytes([0xA0, 0x01, 0x00, 0xA1])
    assert fake_port.query() == CLOSED
    assert FakePort.written == [bytes([0xA0, 0x01, 0x05, 0xA6])]


def test_query_without_reply_reports_no_state(fake_port):
    assert fake_port.query() is None


@pytest.mark.parametrize(
    ("order", "expected"),
    [
        ("break", [bytes([0xA0, 0x01, 0x01, 0xA2]), bytes([0xA0, 0x01, 0x00, 0xA1])]),
        ("make", [bytes([0xA0, 0x01, 0x00, 0xA1]), bytes([0xA0, 0x01, 0x01, 0xA2])]),
    ],
)
def test_reset_sends_the_two_steps_then_queries(fake_port, order, expected):
    FakePort.reply = bytes([0xA0, 0x01, 0x00, 0xA1])
    assert fake_port.reset(order, 0.5) == CLOSED
    assert FakePort.written == expected + [bytes([0xA0, 0x01, 0x05, 0xA6])]


def test_serial_port_that_cannot_be_opened_is_reported(monkeypatch):
    def broken_factory(*args, **kwargs):
        raise serial.SerialException("could not open port")

    relay = Relay(device="/dev/ttyUSB9")
    relay.serial = broken_factory
    monkeypatch.setattr("uartrelay.core.time.sleep", lambda s: None)
    with pytest.raises(RelayError, match="/dev/ttyUSB9"):
        relay.query()


def test_query_asks_again_when_the_first_reply_is_invalid(fake_port):
    replies = iter([bytes([0x01, 0x00, 0xA1]), bytes([0xA0, 0x01, 0x00, 0xA1])])
    fake_port._exchange = lambda payload, wait_s: next(replies)
    assert fake_port.query() == CLOSED
