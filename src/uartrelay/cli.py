# SPDX-License-Identifier: Apache-2.0
# Copyright (c) 2026 Junbo Zheng

"""Command line interface: `uartrelay [action] [channel]`."""

import argparse
import sys
from importlib.metadata import PackageNotFoundError, version

from . import __version__
from .core import OP_CLOSE, OP_OPEN, OP_TOGGLE, Relay, RelayError, default_device

WIRING_HELP = """\
contact (a two-position switch, the same on every channel):
  close -> COM connects to NO; NC is disconnected
  open  -> COM connects to NC; NO is disconnected
  The channel is closed after the relay is powered on.

reset wiring (channel N uses COMN and NON):
  reset pin idle HIGH, wired through NO:  COMN -> reset pin, NON -> idle voltage
  reset pin idle LOW, wired through NC:   COMN -> reset pin, NCN -> GND
  Use --order make for the NC wiring."""


def _version() -> str:
    # Installed metadata is the source of truth; fall back to the in-tree
    # __init__ string for zero-install runs (main.py shim, editable checkouts).
    try:
        return version("uartrelay")
    except PackageNotFoundError:
        return __version__


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="uartrelay",
        description=f"uartrelay {_version()} — control a USB relay module.",
        epilog=WIRING_HELP,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    p.add_argument(
        "-V",
        "--version",
        action="version",
        version=f"uartrelay {_version()}",
        help="Show the version and exit",
    )
    p.add_argument(
        "action",
        nargs="?",
        choices=["status", "open", "close", "toggle", "reset"],
        default="status",
        help="action to run (default: status)",
    )
    p.add_argument(
        "channel",
        nargs="?",
        choices=["1", "2", "3", "4", "all"],
        default="1",
        metavar="{1,2,3,4,all}",
        help="relay channel (default: 1); all applies the action to all four",
    )
    p.add_argument(
        "--order",
        choices=["break", "make"],
        default="break",
        help="reset order: break = open then close (default), make = close then open",
    )
    p.add_argument(
        "--delay",
        type=float,
        default=0.5,
        help="seconds to hold the first state during reset (default: 0.5)",
    )
    p.add_argument(
        "--device",
        default=None,
        help=(
            "serial device of the relay (default: /dev/ttyUSB0 on Linux, the first "
            "/dev/tty.usbserial* on macOS, COM3 on Windows)"
        ),
    )
    return p


ALL_CHANNELS = [1, 2, 3, 4]


def print_status(rows: list[tuple[int, int | None, bytes]]) -> None:
    """Print one table row per channel: channel, state, LED and raw reply.

    The LED of a channel is on while the channel is open.
    """
    table = [("Channel", "State", "LED", "Reply")]
    for channel, state, reply in rows:
        if state is None:
            state_text, led = "unknown", "-"
        else:
            state_text, led = ("open", "on") if state else ("closed", "off")
        table.append((str(channel), state_text, led, reply.hex(" ") or "(none)"))
    widths = [max(len(row[i]) for row in table) for i in range(4)]
    for n, row in enumerate(table):
        print("  ".join(cell.ljust(width) for cell, width in zip(row, widths)).rstrip())
        if n == 0:
            print("  ".join("-" * width for width in widths))


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    channels = ALL_CHANNELS if args.channel == "all" else [int(args.channel)]
    device = args.device or default_device()
    ops = {"open": OP_OPEN, "close": OP_CLOSE, "toggle": OP_TOGGLE}
    rows: list[tuple[int, int | None, bytes]] = []
    failed = False

    for channel in channels:
        relay = Relay(addr=channel, device=device)
        try:
            if args.action == "status":
                state = relay.query()
            elif args.action == "reset":
                state = relay.reset(args.order, args.delay)
            else:
                relay.command(ops[args.action])
                state = relay.query()
        except RelayError as e:
            print(f"error: {e}", file=sys.stderr)
            return 1
        if args.action == "status":
            rows.append((channel, state, relay.last_reply))
            failed = failed or state is None
            continue
        print(f"status reply {relay.last_reply.hex(' ') or '(none)'}")
        if state is None:
            print(
                f"error: no valid status reply from channel {channel}", file=sys.stderr
            )
            return 1
        print(
            f"{args.action}: OK, channel {channel} is {'open' if state else 'closed'}"
        )

    if args.action == "status":
        print_status(rows)
        return 1 if failed else 0
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
