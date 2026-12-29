# uartrelay

[![License: Apache 2.0](https://img.shields.io/badge/License-Apache_2.0-blue.svg)](https://github.com/Junbo-Zheng/uartrelay/blob/main/LICENSE)

Command line tool for a USB relay module with two or four channels. It talks to the
module on its serial port and can also reset a board wired to one of the relay contacts.

![How uartrelay works](https://raw.githubusercontent.com/Junbo-Zheng/uartrelay/main/assets/uartrelay-arch.png)

`uartrelay` runs on the host computer. It builds a four-byte frame for one
relay channel, writes it to the serial port with `pyserial`, and the USB serial
adapter forwards it to the relay module. The module switches the selected
channel, and the channel's contact connects or disconnects the board's reset
pin. After a command the module is asked for the channel state, so a reported
state is what the module answered.

## Features

- **Query and switch** each channel: `status`, `open`, `close`, `toggle`
- **Reset a board** wired to a relay contact with one command, in either order
- **Read-back confirmation**: every action ends with a status query, and the exit code
  tells whether the module confirmed the new state

## Requirements

- Python 3.12 or later
- Linux, macOS or Windows
- The relay module on a serial port, 9600 baud. The default port is `/dev/ttyUSB0`
  on Linux, the first `/dev/tty.usbserial*` on macOS and `COM3` on Windows; pass
  `--device` when the adapter is elsewhere.

`pyserial` is installed together with this tool.

## Installation

```bash
pip install .
```

This installs the `uartrelay` command. To try the tool without installing it, run it
from the source tree with `pyserial` installed:

```bash
python main.py status
```

## Usage

```
uartrelay [action] [channel]
```

| Argument | Values | Default |
|---|---|---|
| `action` | `status`, `open`, `close`, `toggle`, `reset` | `status` |
| `channel` | `1`, `2`, `3`, `4`, `all` | `1`; `all` applies the action to all four channels |

```bash
uartrelay              # state of channel 1
relay status all   # state of all four channels
uartrelay status 2     # state of channel 2
uartrelay close        # close channel 1
relay close all    # close all four channels
uartrelay reset        # reset the board wired to channel 1
```

`status` prints one row per channel. The LED of a channel is on while the channel
is open and off while it is closed:

```
Channel  State   LED  Reply
-------  ------  ---  -----------
1        closed  off  a0 01 00 a1
2        closed  off  a0 02 00 a2
3        closed  off  a0 03 00 a3
4        closed  off  a0 04 00 a4
```

> [!NOTE]
> The module answers a status query for any channel number, also for channels it does
> not have. A reply for channel 3 or 4 does not prove that the channel exists; check
> the LEDs on the module to see which channels it has.

| Option | Default | Description |
|---|---|---|
| `--device` | see [Requirements](#requirements) | Serial device of the relay |
| `--order` | `break` | Order of the reset steps, see [Reset a board](#reset-a-board) |
| `--delay` | `0.5` | Seconds to hold the first state during a reset |
| `-V`, `--version` | | Print the version |

`uartrelay --help` prints the same information, together with the wiring summary.

### Exit codes

| Code | Meaning |
|---|---|
| `0` | The module confirmed the requested state |
| `1` | The serial port could not be used, or the relay did not confirm the action |

## Wiring

Each channel is a two-position switch with three terminals: `COM` is the moving
contact, `NO` and `NC` are the two fixed terminals.

| Channel state | LED | Contact |
|---|---|---|
| closed | off | `COM` is connected to `NO`, `NC` is disconnected |
| open | lit | `COM` is connected to `NC`, `NO` is disconnected |

The state names describe the `COM`-`NO` pair: `close` closes that pair. After the relay
is powered on, every channel is closed.

### Reset a board

A reset pin is released when it sits at its idle level, and asserted when it is pulled
to the other level. Measure the idle voltage at the reset point before wiring anything.

| Reset pin at idle | Wiring | What a reset does | Order |
|---|---|---|---|
| High | `COM` to the reset pin, `NO` to the idle voltage | `open` disconnects the pin and it drops to 0 V; `close` reconnects it | `break` (default): open, then close |
| Low | `COM` to the reset pin, `NC` to GND | `close` is the idle state; `open` connects the pin to GND | `make`: close, then open |

```bash
uartrelay reset 1                    # reset pin idle high, wired through NO
uartrelay reset 1 --order make       # reset pin idle low, wired through NC
```

The channel returns to its idle state when the reset ends, so the board runs after a
`reset`. To confirm a reset, check that `uartrelay status` reports the idle state and that
the board starts again.

### Use before flashing

A flash tool usually needs the board to reset while the tool is already waiting for
it. With the board's reset pin wired to the relay:

1. Start the flash tool.
2. About 1.5 seconds later, run `uartrelay reset 1`.
3. Wait for the flash tool to finish.

The relay resets the board regardless of what its firmware is doing, so it also works
when the board is stuck and does not answer a reset command on its console.

## Development

```bash
pip install -e ".[dev]"   # pytest and ruff
pytest                    # runs against src/, no install of the package needed
ruff check src tests main.py
ruff format --check src tests main.py
```

## License

This project is licensed under the Apache License, Version 2.0. See
[LICENSE](https://github.com/Junbo-Zheng/uartrelay/blob/main/LICENSE) or <https://www.apache.org/licenses/LICENSE-2.0> for the
full text.
