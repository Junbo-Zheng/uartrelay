# SPDX-License-Identifier: Apache-2.0
# Copyright (c) 2026 Junbo Zheng

"""Speak the relay module's serial protocol on a serial port."""

import glob
import platform
import time

import serial

HEADER = 0xA0
OP_CLOSE = 0x00
OP_OPEN = 0x01
OP_TOGGLE = 0x04
OP_QUERY = 0x05

CLOSED = 0
OPEN = 1

REPLY_WAIT_S = 3.0
# The first byte of a reply can be lost when the module answers after a long
# idle time, so an invalid reply is asked for once more.
QUERY_TRIES = 2
# The adapter needs a short moment after the port is opened before it takes
# the first frame reliably.
DRAIN_WAIT_S = 0.05
# open and close get no reply; only wait for the frame to leave the port.
SILENT_WAIT_S = 0.05
# One read waits this long for more bytes of a reply.
READ_TIMEOUT_S = 0.2


class RelayError(Exception):
    """The relay could not be reached or did not confirm an action."""


def default_device() -> str:
    """Return the usual serial port of a USB serial adapter on this system."""
    system = platform.system()
    if system == "Windows":
        return "COM3"
    if system == "Darwin":
        ports = sorted(glob.glob("/dev/tty.usbserial*"))
        return ports[0] if ports else "/dev/tty.usbserial"
    return "/dev/ttyUSB0"


def frame(addr: int, op: int) -> list[int]:
    """Build `A0 <addr> <op> <checksum>`; the checksum is the byte sum mod 256."""
    return [HEADER, addr, op, (HEADER + addr + op) % 0x100]


def parse_state(data: bytes, addr: int) -> int | None:
    """Return CLOSED or OPEN from a status reply, or None if it is not valid."""
    if (
        len(data) != 4
        or data[0] != HEADER
        or data[1] != addr
        or data[3] != (data[0] + data[1] + data[2]) % 0x100
    ):
        return None
    return OPEN if data[2] == 1 else CLOSED


class Relay:
    """One relay channel of the module on `device`."""

    def __init__(self, addr: int = 1, device: str = "/dev/ttyUSB0", baud: int = 9600):
        self.addr = addr
        self.device = device
        self.baud = baud
        # Kept as an attribute so tests can replace the port.
        self.serial = serial.Serial
        # Bytes of the most recent status reply.
        self.last_reply = b""

    def _exchange(self, payload: list[int], wait_s: float) -> bytes:
        """Write one frame and return what the module answers within `wait_s`.

        The port is opened per frame: the module is idle between commands and
        other tools may use the port in between. Reading stops as soon as a
        reply is complete or stops growing.
        """
        try:
            with self.serial(self.device, self.baud, timeout=READ_TIMEOUT_S) as port:
                time.sleep(DRAIN_WAIT_S)
                port.reset_input_buffer()
                port.write(bytes(payload))
                buf = bytearray()
                deadline = time.time() + wait_s
                while time.time() < deadline:
                    data = port.read(4 - len(buf))
                    if not data and buf:
                        break
                    buf += data
                    if len(buf) >= 4:
                        break
                if not buf:
                    time.sleep(SILENT_WAIT_S)
        except serial.SerialException as e:
            raise RelayError(f"cannot use serial port {self.device}: {e}") from e
        return bytes(buf)

    def query(self) -> int | None:
        """Return the state the module reports, or None when no reply is valid.

        The last raw reply is kept in `last_reply` for the caller to show.
        """
        for _ in range(QUERY_TRIES):
            data = self._exchange(frame(self.addr, OP_QUERY), REPLY_WAIT_S)
            state = parse_state(data, self.addr)
            self.last_reply = data
            if state is not None:
                return state
        return None

    def command(self, op: int) -> None:
        """Send open, close or toggle. The module does not answer these."""
        payload = frame(self.addr, op)
        print(f"tx {bytes(payload).hex(' ')}")
        self._exchange(payload, READ_TIMEOUT_S)

    def reset(self, order: str, delay_s: float) -> int | None:
        """Switch the channel to the other state for `delay_s`, then switch back.

        order "break" opens and then closes the channel; "make" closes and
        then opens it. Returns the state read back after the second step.
        """
        first, second = (OP_OPEN, OP_CLOSE) if order == "break" else (OP_CLOSE, OP_OPEN)
        self.command(first)
        time.sleep(delay_s)
        self.command(second)
        return self.query()
