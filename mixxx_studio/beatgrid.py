"""Minimal parser for the BeatGrid protobuf blob stored by Mixxx.

Toolbox4Mixxx needs only ``BeatGrid.first_beat.frame_position`` from this
blob, so a tiny wire-format reader avoids a runtime dependency on protobuf.
"""

from __future__ import annotations

import struct


class BeatGridParseError(ValueError):
    pass


def _read_varint(data: bytes, offset: int) -> tuple[int, int]:
    result = 0
    shift = 0
    for _ in range(10):
        if offset >= len(data):
            raise BeatGridParseError("Truncated varint")
        byte = data[offset]
        offset += 1
        result |= (byte & 0x7F) << shift
        if not byte & 0x80:
            return result, offset
        shift += 7
    raise BeatGridParseError("Varint is too long")


def _fields(data: bytes):
    """Yield (field_number, wire_type, value) for a protobuf message."""
    offset = 0
    while offset < len(data):
        key, offset = _read_varint(data, offset)
        field_number = key >> 3
        wire_type = key & 0x07
        if field_number == 0:
            raise BeatGridParseError("Invalid field number")

        if wire_type == 0:
            value, offset = _read_varint(data, offset)
            yield field_number, wire_type, value
        elif wire_type == 1:
            if offset + 8 > len(data):
                raise BeatGridParseError("Truncated 64-bit field")
            yield field_number, wire_type, data[offset : offset + 8]
            offset += 8
        elif wire_type == 2:
            length, offset = _read_varint(data, offset)
            end = offset + length
            if end > len(data):
                raise BeatGridParseError("Truncated length-delimited field")
            yield field_number, wire_type, data[offset:end]
            offset = end
        elif wire_type == 5:
            if offset + 4 > len(data):
                raise BeatGridParseError("Truncated 32-bit field")
            yield field_number, wire_type, data[offset : offset + 4]
            offset += 4
        else:
            raise BeatGridParseError(f"Unsupported wire type {wire_type}")


def parse_first_beat_frame_position(blob: bytes | bytearray | memoryview) -> int | None:
    """Return BeatGrid.first_beat.frame_position, if that field is present."""
    if blob is None:
        return None
    data = bytes(blob)
    if not data:
        return None

    first_beat_payload: bytes | None = None
    try:
        for field_number, wire_type, value in _fields(data):
            # BeatGrid: 1 = Bpm, 2 = Beat (first_beat)
            if field_number == 2 and wire_type == 2:
                first_beat_payload = value
    except BeatGridParseError:
        return None

    if first_beat_payload is None:
        return None

    frame_position: int | None = None
    try:
        for field_number, wire_type, value in _fields(first_beat_payload):
            # Beat: 1 = int32 frame_position
            if field_number == 1 and wire_type == 0:
                frame_position = value
    except BeatGridParseError:
        return None

    if frame_position is None:
        return None

    # int32 negative values are encoded as 64-bit/10-byte varints.
    if frame_position > 0x7FFFFFFF:
        frame_position &= 0xFFFFFFFF
        if frame_position >= 0x80000000:
            frame_position -= 0x100000000
    return frame_position


def calculate_beat_inizio(
    blob: bytes | bytearray | memoryview,
    sample_rate: float | int | None,
    bpm: float | int | None,
) -> float | None:
    """Convert Mixxx's frame-based beat position to seconds (Rekordbox Inizio)."""
    try:
        sample_rate_value = float(sample_rate)
        bpm_value = float(bpm)
    except (TypeError, ValueError):
        return None
    if sample_rate_value <= 0 or bpm_value <= 0:
        return None

    frame_position = parse_first_beat_frame_position(blob)
    if frame_position is None:
        return None

    beat_length = 60.0 / bpm_value
    position = frame_position / sample_rate_value

    # Keep the original script's convention: the first beat lies in the first
    # beat interval. Modulo also handles exact multiples and negative frames.
    return position % beat_length


def encode_beatgrid(
    frame_position: int | None = None,
    bpm: float | None = None,
) -> bytes:
    """Encode a minimal BeatGrid blob (useful for tests and fixtures)."""
    payload = b""
    if bpm is not None:
        bpm_message = b"\x09" + struct.pack("<d", float(bpm))
        payload += b"\x0a" + _encode_varint(len(bpm_message)) + bpm_message
    if frame_position is not None:
        beat_message = b"\x08" + _encode_varint(int(frame_position) & 0xFFFFFFFFFFFFFFFF)
        payload += b"\x12" + _encode_varint(len(beat_message)) + beat_message
    return payload


def _encode_varint(value: int) -> bytes:
    value &= 0xFFFFFFFFFFFFFFFF
    out = bytearray()
    while True:
        byte = value & 0x7F
        value >>= 7
        if value:
            out.append(byte | 0x80)
        else:
            out.append(byte)
            return bytes(out)
