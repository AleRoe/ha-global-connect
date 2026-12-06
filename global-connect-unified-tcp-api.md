# Global Connect Unified TCP API

## Scope

This specification is a Global Connect-only profile of the Global Cache Unified TCP API, version 1.1.2, effective April 25, 2024 (PN 200113-01). It contains only connection behavior, commands, responses, parameters, notifications, and errors marked as applicable to the **Global Connect** product family in the source document.

It intentionally excludes GC-100, iTach, and Flex-only behavior. Network discovery is not specified because it is not defined by the supplied Unified TCP API document.

Normative keywords such as MUST and SHOULD below describe requirements already imposed by the source protocol or direct interoperability consequences of those requirements.

## 1. Transport and framing

| Property | Global Connect value |
|---|---|
| API transport | Raw TCP |
| API port | `4998` |
| Maximum simultaneous API connections | `8` |
| Request encoding | Printable text |
| Request terminator | Carriage return, ASCII 13 (`\r`) |
| Response terminator | Carriage return, ASCII 13 (`\r`) |
| Case sensitivity | Commands and parameters are case-sensitive |
| Parameter delimiter | Comma (` , `) |
| Module/port separator | Colon (`:`) |
| Connection lifetime | Momentary or persistent |

Requests normally have this form:

```text
command,<module>:<port>,<parameter1>,...,<parameterN>\r
```

Responses normally have this form:

```text
response,<module>:<port>,<parameter1>,...,<parameterN>\r
```

Some commands return multiple response lines. A persistent connection can also carry unsolicited state or receive data after a notification/receive mode has been enabled. A client therefore MUST frame input by `\r` and MUST distinguish command responses from asynchronous messages.

### 1.1 Command serialization

The source protocol describes a serialized command/response pattern. A client SHOULD allow only one response-bearing command to be outstanding on a TCP API connection at a time. This avoids ambiguous correlation because most responses carry no client-generated request identifier. The `sendir` command is the exception that provides an application-selected `ID` echoed by `completeir`.

## 2. Capability model

Each Global Connect TCP endpoint reports a host module and, where present, one functional module. The functional module address is `1`. The supported functional classes are:

- Infrared (`IR`)
- Serial (`SERIAL`)
- Relay (`RELAY`)
- Sensor (`SENSOR`)
- HDMI matrix/switch (`SWITCH`)

Clients MUST use `getdevices` instead of assuming the installed class or port count.

## 3. Common commands

### 3.1 `getversion`

Returns the firmware version of the connected Global Connect endpoint.

**Request**

```text
getversion\r
```

**Response**

```text
<version>\r
```

Known Global Connect firmware-number families from the source:

| Module family | Version pattern |
|---|---|
| Infrared | `710-4001-XX` |
| Serial | `710-4002-XX` |
| Relay | `710-4003-XX` |
| Switch | `710-4004-XX` |

The version string is opaque to the protocol client; the listed patterns are descriptive, not a validation rule.

### 3.2 `getdevices`

Enumerates the endpoint's capabilities.

**Request**

```text
getdevices\r
```

**Response**

```text
device,<module>,<ports> <type>[_<subtype>]\r
...
endlistdevices\r
```

**Properties**

| Property | Allowed value |
|---|---|
| `module` | `0` or `1` |
| `ports` | `0` through `6` |
| Host type | `MODULE` |
| Functional type | `IR`, `SERIAL`, `RELAY`, `SENSOR`, or `SWITCH` |
| `SENSOR` subtype | `DIGITAL` |
| `IR` subtype | `IN` or `OUT` |
| `SERIAL` subtype | `RS232` |
| `RELAY` subtype | `SPST_3A` |
| `SWITCH` subtype | `HDMI_3:1` |

**Example**

```text
getdevices\r
device,0,0 MODULE\r
device,1,6 RELAY_SPST_3A\r
endlistdevices\r
```

### 3.3 `get_NET`

Returns network configuration. Global Connect does **not** support `set_NET` in this API version.

**Request**

```text
get_NET,0:1\r
```

**Response**

```text
NET,0:1,<cfglock>,<IPconfig>,<IPaddr>,<subnet>,<gateway>\r
```

**Properties**

| Property | Allowed value |
|---|---|
| `cfglock` | `UNLOCKED` or `LOCKED` |
| `IPconfig` | `STATIC` or `DHCP` |
| `IPaddr` | IPv4 address |
| `subnet` | IPv4 subnet mask |
| `gateway` | IPv4 gateway address |

## 4. Infrared module

Unless stated otherwise, the module address is `1` and the port is `1`, `2`, or `3`.

### 4.1 `get_IR` and `set_IR`

Reads or changes an IR port's functional mode.

**Requests**

```text
get_IR,1:<port>\r
set_IR,1:<port>,<mode>\r
```

**Response**

```text
IR,1:<port>,<mode>\r
```

**Modes applicable to Global Connect**

| Mode | Meaning | Constraint |
|---|---|---|
| `IR` | Infrared emitter | Default |
| `IR_BLASTER` | Infrared blaster | Port `3` only |
| `SENSOR` | Polled sensor input | - |
| `SENSOR_NOTIFY` | Sensor input with change notification | - |
| `SERIAL` | RS232 or RS485 serial mode | Listed as supported by the source compatibility table |
| `RECEIVER` | Infrared receiver | - |

### 4.2 `sendir`

Transmits an IR code.

**Request**

```text
sendir,1:<port>,<ID>,<freq>,<repeat>,<offset>,<on1>,<off1>,...,<onN>,<offN>\r
```

**Responses**

```text
completeir,1:<port>,<ID>\r
```

or, when the port is already transmitting a different IR code:

```text
busyir\r
```

**Properties**

| Property | Allowed value / rule |
|---|---|
| `port` | `1` through `3` |
| `ID` | Integer `0` through `65535`; selected by the client and echoed by `completeir` |
| `freq` | Integer `15000` through `500000` Hz |
| `repeat` | Integer `1` through `20` |
| `offset` | Integer `1` through `383`; when repeating, it identifies the repeat start and must be odd |
| `onX` | Integer `4` through `50000` carrier-frequency periods |
| `offX` | Integer `4` through `50000` carrier-frequency periods |
| Pulse sequence | Equal number of `on` and `off` values |
| Minimum state duration | Every `on` and `off` state must be at least 80 microseconds at the chosen frequency |

If the same code is already being transmitted, Global Connect adds the new request's repeat value. The source explicitly states that the reset-style smooth continuous repeat behavior is not yet supported by Global Connect in this API revision. This difference matters: a client must not assume that resending an identical request resets the remaining repeat count.

The compressed Global Cache IR format is also accepted: up to 15 previously introduced pulse pairs may be substituted by assigned uppercase alphanumeric characters.

### 4.3 `stopir`

Stops active IR transmission on a port.

**Request and echoed response**

```text
stopir,1:<port>\r
```

If another client originated the active transmission, that originator also receives the stop response.

### 4.4 `get_IRL` and `stop_IRL`

Enables or disables the built-in IR learner. The learner is bound to the TCP connection that enabled it.

**Enable**

```text
get_IRL\r
IR Learner Enabled\r
```

While enabled, each learned sequence is streamed to that connection as a complete Global Cache-format `sendir` string with module and port fixed to `1:1`.

**Disable**

```text
stop_IRL\r
IR Learner Disabled\r
```

Closing the connection also disables the learner.

### 4.5 `receiveIR`

Enables or disables IR receive mode on a port previously configured as `RECEIVER`.

**Request and response**

```text
receiveIR,1:<port>,<mode>\r
```

| Property | Allowed value |
|---|---|
| `port` | `1` through `3` |
| `mode` | `enabled` or `disabled` |

While enabled, received signals are streamed to the enabling connection as Global Cache-format `sendir` strings.

Source limitation: the returned IR code currently reports port `1` regardless of the physical receive port. This discrepancy matters because software cannot reliably infer the originating receive port from the returned code; it must retain the receive session context.

## 5. Serial module

### 5.1 Transparent serial bridge

| Property | Global Connect value |
|---|---|
| Transport | Raw TCP |
| Serial bridge port | `4999` |
| Maximum simultaneous bridge connections | `8` |
| Data transformation | None; bytes are passed transparently |

A client SHOULD send each complete serial command or data sequence in one network write/packet where practical. Multiple clients can transmit concurrently, and data split across packets can be interleaved with another client's packet. The implication is that application-level serial commands may be corrupted if one logical command is fragmented while other clients are active.

Incoming serial data is packetized and sent to all connected clients when either the receive buffer approaches capacity or an idle-time threshold based on baud rate expires.

### 5.2 `get_SERIAL` and `set_SERIAL`

Reads or changes the serial configuration.

**Requests**

```text
get_SERIAL,1:1\r
set_SERIAL,1:1,<baudrate>,<flowcontrol>,<parity>[,<stopbits>]\r
```

**Response**

```text
SERIAL,1:1,<baudrate>,<flowcontrol>,<parity>[,<stopbits>]\r
```

**Properties**

| Property | Allowed value |
|---|---|
| `baudrate` | Integer `300` through `115200` bits/s |
| `flowcontrol` | `FLOW_NONE` or `FLOW_HARDWARE` |
| `parity` | `PARITY_NO`, `PARITY_ODD`, or `PARITY_EVEN` |
| `stopbits` | `STOPBITS_1` or `STOPBITS_2` |

`cable_id` is omitted because it is Flex-only.

## 6. Relay module

The Global Connect relay module has module address `1`, ports `1` through `6`, and SPST states only. The configurable-relay commands `get_RELAY` and `set_RELAY` are omitted because the source marks them as Flex-only.

### 6.1 `getstate` and `setstate`

Reads, monitors, or changes relay output state.

**Requests**

```text
getstate,1:<port>[,notify]\r
setstate,1:<port>,<state>[,<period>]\r
```

**Response and TCP notification**

```text
state,1:<port>,<state>\r
```

**Properties**

| Property | Allowed value / rule |
|---|---|
| `port` | `1` through `6` |
| `state` | `0` = off/open; `1` = on/closed |
| `notify` | Enables state-change messages on the requesting TCP connection |
| `period` | Optional pulse duration, `1` through `4294967295` milliseconds |

With `period`, the relay changes to the requested state for the specified duration and then returns to its previously held state. A later timed `setstate` received before expiry replaces the prior period. Relay state is not persistent across reset or power loss and returns to `0` (off/open).

## 7. Sensor input

Sensor functionality is exposed by ports of an IR module configured as `SENSOR` or `SENSOR_NOTIFY`. Module address is `1`; ports are `1` through `3`.

### 7.1 `getstate`

**Request**

```text
getstate,1:<port>[,notify]\r
```

**Response and TCP notification**

```text
state,1:<port>,<state>\r
```

| Property | Allowed value |
|---|---|
| `state` | `0` = off/open; `1` = on/closed |
| `notify` | Enables state-change messages on the requesting TCP connection |

### 7.2 `get_SENSORNOTIFY` and `set_SENSORNOTIFY`

Reads or changes UDP sensor-notification settings.

**Requests**

```text
get_SENSORNOTIFY,1:<port>\r
set_SENSORNOTIFY,1:<port>,<n_port>,<n_interval>[,<debounce>]\r
```

**Response**

```text
SENSORNOTIFY,1:<port>,<n_port>,<n_interval>[,<debounce>]\r
```

**Properties**

| Property | Allowed value / rule |
|---|---|
| `port` | `1` through `3` |
| `n_port` | `0` disables all UDP notifications; otherwise UDP port `1` through `65535` |
| `n_interval` | `0` disables periodic notifications; otherwise interval `1` through `65535` seconds |
| `debounce` | `10us` through `1s`; units may be `us`, `ms`, or `s`; default `100ms`; omitted units mean seconds |

UDP notifications use the same payload as `getstate`:

```text
state,1:<port>,<state>\r
```

The destination multicast details are not defined in the supplied Unified TCP document, so they are intentionally not specified here.

## 8. HDMI 3:1 switch module

The HDMI module address is `1`, with input ports `1` through `3` and output port `1`.

### 8.1 `getstate` and `setstate`

Reads, monitors, or changes the input/output selection.

**Requests**

```text
getstate,1:<in_port>[,notify]\r
setstate,1:<in_port>,<out_port>\r
```

**Response and TCP notification**

```text
state,1:<in_port>,<state>\r
```

**Properties**

| Property | Allowed value / rule |
|---|---|
| `in_port` | `1` through `3`; `0` disables the specified output |
| `out_port` | `1`; `0` disables the specified input |
| `state` | Selected output port (`1`) or `0` when disabled |
| `notify` | Enables state-change messages on the requesting TCP connection |

Selecting an input disables the previously selected input. Disabling the selected input also disables the output, and disabling the selected output also disables the selected input.

Source behavior note: the document says disabling a selected input currently disables the output even when that input is already disabled, and describes this as unintended. Clients should therefore read back state instead of predicting the resulting selection.

### 8.2 `getactive`

Returns whether powered HDMI devices are connected to the switch ports.

**Request**

```text
getactive,1\r
```

**Multi-line response**

```text
active,1\r
OUT:\r
1,<state>\r
IN:\r
1,<state>\r
2,<state>\r
3,<state>\r
endactive,1\r
```

`state` is `true` or `false`.

### 8.3 `CEC` transmit mode

Sends an HDMI CEC message through output `1`. Only devices on the currently selected/active switch path are reachable.

**Request**

```text
CEC,1:1,TX,<message>\r
```

**Response**

```text
CEC,1:1,TX,<message>[,<acknowledge>]\r
```

| Property | Allowed value / rule |
|---|---|
| `message` | `1` to `16` colon-delimited ASCII hexadecimal bytes |
| `acknowledge` | `ACK`, `!ACK`, `NACK`, or absent |

- A successful unicast returns `ACK`.
- A failed unicast is attempted up to three times total; each failed attempt can produce `!ACK`, followed by `ERR SW011` after final failure.
- A rejected broadcast returns `NACK`.
- An accepted broadcast has no acknowledgement value. The source notes that current firmware may append an unintended trailing comma; parsers SHOULD tolerate it.

The first CEC byte contains source and destination logical addresses, the second is the opcode, and remaining bytes are opcode data. Detailed HDMI CEC opcode semantics are outside the supplied API document.

### 8.4 `CEC` receive mode

Enables or disables monitoring of CEC traffic on output `1`.

**Request**

```text
CEC,1:1,RX,<enable>\r
```

**Enable values**

| Meaning | Accepted values |
|---|---|
| Enable | `enabled`, `on`, or `1` |
| Disable | `disabled`, `off`, or `0` |

**Asynchronous response**

```text
CEC,1:1,RX,<message>[,<acknowledge>]\r
```

`message` and `acknowledge` follow the transmit-mode rules. Monitoring remains associated with the TCP connection that enabled it.

## 9. Change notifications

### 9.1 TCP notifications

Appending `notify` to a supported `getstate` request enables change notifications for that port on the requesting TCP connection:

```text
getstate,1:<port>,notify\r
```

The initial state and subsequent changes use the same response shape:

```text
state,1:<port>,<state>\r
```

Notification subscriptions persist only for the life of that TCP connection. Reconnection therefore requires the client to resubscribe every desired port.

### 9.2 UDP sensor notifications

Only sensor inputs expose configurable UDP notifications in this profile. See `get_SENSORNOTIFY` and `set_SENSORNOTIFY`. The payload matches the sensor `state` response.

## 10. Error responses

Global Connect errors have this form:

```text
ERR <error_code>\r
```

### 10.1 Common errors

| Code | Meaning |
|---|---|
| `001` | Unknown command |
| `002` | Invalid command syntax |
| `003` | Invalid module or port address |
| `004` | Missing carriage return |
| `005` | Operation not supported |
| `007` | Internal error |

### 10.2 Infrared errors

| Code | Meaning |
|---|---|
| `IR001` | Invalid ID |
| `IR002` | Invalid frequency |
| `IR003` | Invalid repeat value |
| `IR004` | Invalid offset |
| `IR005` | Invalid pulse count |
| `IR006` | Uneven pulse counts |
| `IR008` | Output port busy |
| `IR020` | IR receive input port busy |
| `IR021` | IR receive input overflow |

The source does not mark `IR007` (code too long) as applicable to Global Connect, so it is excluded.

### 10.3 Serial errors

| Code | Meaning |
|---|---|
| `SL001` | Invalid baud rate |
| `SL002` | Invalid flow control |
| `SL003` | Invalid parity |
| `SL004` | Invalid stop bits |
| `SL006` | Invalid duplex value |

`SL007` (invalid gender) is excluded because the source does not mark it as applicable to Global Connect.

### 10.4 Relay errors

| Code | Meaning |
|---|---|
| `RO001` | Invalid logical relay type |
| `RO002` | Invalid logical relay state |
| `RO003` | Unsupported relay operation |
| `RO004` | Logical relay disabled or unavailable |

### 10.5 Sensor errors

| Code | Meaning |
|---|---|
| `SI001` | Sensor unavailable |
| `SI002` | Invalid sensor-notification port |
| `SI003` | Invalid sensor-notification interval |

### 10.6 HDMI matrix/switch errors

| Code | Meaning |
|---|---|
| `SW001` | Invalid input/output selection |
| `SW010` | CEC frame too large |
| `SW011` | CEC transmit error |

## 11. Source deviations and implementation implications

These are inconsistencies or limitations in the supplied source, not extensions to the protocol:

1. **Sensor notification example mismatch:** one example requests UDP port `54321` but shows response port `12345`. This appears to be a source typo. An implementation must parse the actual device response and must not encode that example mismatch as behavior.
2. **IR receive port reporting:** received IR strings currently report port `1` regardless of the actual port. An implementation must track which receive session produced the data rather than trusting the embedded port.
3. **Broadcast CEC trailing comma:** accepted broadcasts may end in an extra comma. A strict comma-count parser would reject valid firmware output, so parsers should accept both forms.
4. **HDMI disable behavior:** disabling an already disabled selected input may also disable the output, although the source calls that unintended. Clients should refresh state after changes.
5. **IR repeat behavior:** Global Connect adds repeat values for identical active `sendir` requests; it does not implement the reset-style smooth-repeat behavior described for other product families. Assuming reset semantics can extend transmission beyond the intended duration.
6. **Connection-scoped modes:** TCP state notifications, IR learning, IR receiving, and CEC receiving end when their connection closes. A reconnecting client must restore every required subscription/mode.
7. **No request IDs for most commands:** unsolicited messages and normal replies share a stream. Concurrent outstanding commands can make response ownership ambiguous, so command serialization is required for a deterministic client.

## 12. Explicitly excluded commands and properties

The following items appear in the Unified TCP API but are not applicable to Global Connect according to its compatibility tables:

- `blink`
- `set_NET`
- `get_RELAY`
- `set_RELAY`
- Flex cable IDs and configurable relay types
- GC-100/iTach/Flex-only IR modes and limits
- `IR007` and `SL007` error codes
- GC-100 `statechange` notification format

## Source

Global Cache, *Global Cache Unified TCP API*, version 1.1.2, effective April 25, 2024, PN 200113-01. Filtered from the user-supplied file `C:\Users\Alexander\Downloads\api-gc-unifiedtcp.pdf`.
