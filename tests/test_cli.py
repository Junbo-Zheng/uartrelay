# SPDX-License-Identifier: Apache-2.0
# Copyright (c) 2026 Junbo Zheng

import pytest

from uartrelay import __version__
from uartrelay.cli import build_parser, main
from uartrelay.core import (
    CLOSED,
    OP_CLOSE,
    OP_OPEN,
    OP_TOGGLE,
    OPEN,
)


@pytest.mark.parametrize("flag", ["--version", "-V"])
def test_version_flag_prints_and_exits(flag, capsys):
    with pytest.raises(SystemExit) as exc:
        main([flag])
    assert exc.value.code == 0
    assert __version__ in capsys.readouterr().out


def test_defaults_are_status_on_channel_1():
    args = build_parser().parse_args([])
    assert (args.action, args.channel, args.order, args.delay) == (
        "status",
        "1",
        "break",
        0.5,
    )


@pytest.mark.parametrize(
    ("argv", "message"),
    [
        (["reset", "5"], "invalid choice: '5'"),
        (["reset", "ALL"], "invalid choice: 'ALL'"),
        (["fly"], "invalid choice: 'fly'"),
        (["reset", "1", "2"], "unrecognized arguments"),
    ],
)
def test_unknown_action_or_channel_is_rejected(argv, message, capsys):
    with pytest.raises(SystemExit) as exc:
        build_parser().parse_args(argv)
    assert exc.value.code == 2
    assert message in capsys.readouterr().err


class FakeRelay:
    """Stands in for Relay; `commands` records the op codes that were sent."""

    commands: list[int] = []
    state = CLOSED
    last_reply = bytes([0xA0, 0x01, 0x00, 0xA1])

    def __init__(self, **kwargs) -> None:
        pass

    def command(self, op):
        FakeRelay.commands.append(op)

    def reset(self, order, delay_s):
        first, second = (OP_OPEN, OP_CLOSE) if order == "break" else (OP_CLOSE, OP_OPEN)
        FakeRelay.commands += [first, second]
        return FakeRelay.state

    def query(self):
        return FakeRelay.state


@pytest.fixture
def fake_relay(monkeypatch):
    FakeRelay.commands = []
    FakeRelay.state = CLOSED
    monkeypatch.setattr("uartrelay.cli.Relay", FakeRelay)
    return FakeRelay


def status_table(*channels: int) -> list[str]:
    """The lines print_status writes for channels that are all closed."""
    return [
        "Channel  State   LED  Reply",
        "-------  ------  ---  -----------",
    ] + [f"{c}        closed  off  a0 01 00 a1" for c in channels]


@pytest.mark.parametrize(
    ("argv", "expected"),
    [
        ([], status_table(1)),
        (["status", "all"], status_table(1, 2, 3, 4)),
        (["status", "2"], status_table(2)),
        (["status", "4"], status_table(4)),
    ],
)
def test_status_prints_one_table_row_per_channel(fake_relay, capsys, argv, expected):
    fake_relay.state = CLOSED
    assert main(argv) == 0
    assert capsys.readouterr().out.splitlines() == expected


def test_status_row_shows_unknown_when_no_reply_is_valid(fake_relay, capsys):
    fake_relay.state = None
    fake_relay.last_reply = b""
    assert main(["status", "3"]) == 1
    assert capsys.readouterr().out.splitlines()[-1] == "3        unknown  -    (none)"


@pytest.mark.parametrize(
    ("argv", "expected"),
    [
        (["reset"], "reset: OK, channel 1 is closed"),
        (["reset", "2", "--order", "make"], "reset: OK, channel 2 is closed"),
    ],
)
def test_actions_report_the_read_back_state(fake_relay, capsys, argv, expected):
    fake_relay.state = CLOSED
    assert main(argv) == 0
    assert capsys.readouterr().out.splitlines()[-1] == expected


def test_close_all_acts_on_every_channel(fake_relay, capsys):
    assert main(["close", "all"]) == 0
    assert fake_relay.commands == [OP_CLOSE] * 4
    assert capsys.readouterr().out.splitlines()[1::2] == [
        f"close: OK, channel {channel} is closed" for channel in (1, 2, 3, 4)
    ]


def test_reset_all_resets_every_channel(fake_relay):
    assert main(["reset", "all"]) == 0
    assert fake_relay.commands == [OP_OPEN, OP_CLOSE] * 4


def test_other_actions_default_to_channel_1(fake_relay):
    assert main(["close"]) == 0
    assert fake_relay.commands == [OP_CLOSE]


def test_open_reports_open_and_sends_the_open_frame(fake_relay, capsys):
    fake_relay.state = OPEN
    assert main(["open"]) == 0
    assert capsys.readouterr().out.splitlines()[-1] == "open: OK, channel 1 is open"
    assert fake_relay.commands == [OP_OPEN]


def test_toggle_sends_the_toggle_frame(fake_relay):
    assert main(["toggle"]) == 0
    assert fake_relay.commands == [OP_TOGGLE]


def test_reset_with_break_order_opens_then_closes(fake_relay):
    assert main(["reset", "--order", "break"]) == 0
    assert fake_relay.commands == [OP_OPEN, OP_CLOSE]


def test_reset_with_make_order_closes_then_opens(fake_relay):
    assert main(["reset", "--order", "make"]) == 0
    assert fake_relay.commands == [OP_CLOSE, OP_OPEN]


def test_invalid_reply_exits_with_1(fake_relay, capsys):
    fake_relay.state = None
    assert main(["close"]) == 1
    assert "OK" not in capsys.readouterr().out
