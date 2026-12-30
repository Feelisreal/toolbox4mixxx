"""Read cover art for Mixxx tracks without third-party dependencies."""

from __future__ import annotations

import hashlib
import html
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .database import connect_readonly

MAX_ID3_TAG_BYTES = 32 * 1024 * 1024
MAX_MP4_MOOV_BYTES = 32 * 1024 * 1024
MAX_METADATA_BLOCK_BYTES = 32 * 1024 * 1024
MAX_IMAGE_BYTES = 20 * 1024 * 1024
PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"
JPEG_SIGNATURE = b"\xff\xd8\xff"

AVATAR_PALETTES = (
    ("#7A4718", "#4F2D0F"),
    ("#2B4C65", "#1E3648"),
    ("#4A6B53", "#324A39"),
    ("#A6442E", "#753022"),
    ("#6B5A48", "#473B30"),
    ("#8A3B2B", "#5E261D"),
    ("#3F4A2E", "#29311E"),
    ("#5B3C2A", "#3E281B"),
)


@dataclass(frozen=True)
class CoverArt:
    data: bytes
    content_type: str
    etag: str
    placeholder: bool = False


def get_cover_art(db_path: str | Path, track_id: int) -> CoverArt | None:
    """Return cover art (or a generated placeholder) for an active track."""
    if track_id <= 0:
        return None
    with connect_readonly(db_path) as connection:
        row = connection.execute(
            """
            SELECT
                l.artist,
                l.title,
                l.filetype,
                l.coverart_type,
                l.coverart_location,
                l.coverart_color,
                tl.location AS track_path
            FROM library l
            LEFT JOIN track_locations tl ON tl.id = l.location
            WHERE l.id = ? AND COALESCE(l.mixxx_deleted, 0) = 0
            """,
            (int(track_id),),
        ).fetchone()
    if row is None:
        return None
    track = dict(row)
    raw_track_path = str(track.get("track_path") or "")
    track_path = Path(raw_track_path) if raw_track_path else None
    cover_type = _int_value(track.get("coverart_type"))
    image: bytes | None = None
    if cover_type == 1:
        image = _extract_embedded(track_path, str(track.get("filetype") or ""))
    elif cover_type == 2:
        image = _read_file_cover(
            track_path, str(track.get("coverart_location") or "")
        )
    if image and len(image) <= MAX_IMAGE_BYTES:
        content_type = _image_content_type(image)
        if content_type:
            return _result(image, content_type, False)
    return _result(_placeholder(track), "image/svg+xml; charset=utf-8", True)


def _result(data: bytes, content_type: str, placeholder: bool) -> CoverArt:
    return CoverArt(
        data=data,
        content_type=content_type,
        etag='"' + hashlib.sha256(data).hexdigest() + '"',
        placeholder=placeholder,
    )


def _int_value(value: Any) -> int:
    try:
        return int(value or 0)
    except (TypeError, ValueError):
        return 0


def _image_content_type(data: bytes) -> str | None:
    if data.startswith(JPEG_SIGNATURE):
        return "image/jpeg"
    if data.startswith(PNG_SIGNATURE):
        return "image/png"
    if data.startswith((b"GIF87a", b"GIF89a")):
        return "image/gif"
    if data.startswith(b"RIFF") and data[8:12] == b"WEBP":
        return "image/webp"
    return None


def _extract_embedded(path: Path | None, filetype: str) -> bytes | None:
    if path is None or not path.is_file():
        return None
    filetype = filetype.casefold()
    try:
        if filetype == "mp3":
            return _extract_id3(path)
        if filetype in {"m4a", "mp4", "m4b", "aac"}:
            return _extract_mp4(path)
        if filetype == "flac":
            return _extract_flac(path)
        with path.open("rb") as handle:
            head = handle.read(12)
        if head.startswith(b"ID3"):
            return _extract_id3(path)
        if head[4:8] == b"ftyp":
            return _extract_mp4(path)
        if head.startswith(b"fLaC"):
            return _extract_flac(path)
    except OSError:
        return None
    return None


def _read_file_cover(track_path: Path | None, location: str) -> bytes | None:
    location = location.strip()
    if not location:
        return None
    cover_path = Path(location)
    if not cover_path.is_absolute():
        if track_path is None:
            return None
        cover_path = track_path.parent / cover_path
    try:
        if not cover_path.is_file():
            return None
        if cover_path.stat().st_size > MAX_IMAGE_BYTES:
            return None
        data = cover_path.read_bytes()
    except OSError:
        return None
    return data if _image_content_type(data) else None


# -- ID3 / MP3 ---------------------------------------------------------------


def _synchsafe(raw: bytes) -> int:
    if len(raw) < 4:
        return 0
    return (
        ((raw[0] & 0x7F) << 21)
        | ((raw[1] & 0x7F) << 14)
        | ((raw[2] & 0x7F) << 7)
        | (raw[3] & 0x7F)
    )


def _extract_id3(path: Path) -> bytes | None:
    try:
        with path.open("rb") as handle:
            header = handle.read(10)
            if len(header) < 10 or header[:3] != b"ID3":
                return None
            major = header[3]
            if major not in (2, 3, 4):
                return None
            flags = header[5]
            tag_size = _synchsafe(header[6:10])
            if tag_size <= 0 or tag_size > MAX_ID3_TAG_BYTES:
                return None
            tag = handle.read(tag_size)
    except OSError:
        return None
    if not tag:
        return None
    tag_unsync = bool(flags & 0x80)
    if tag_unsync:
        tag = tag.replace(b"\xff\x00", b"\xff")

    pos = 0
    if flags & 0x40:
        if major == 3:
            if len(tag) < 4:
                return None
            pos = 4 + int.from_bytes(tag[:4], "big")
        elif major == 4:
            if len(tag) < 4:
                return None
            pos = _synchsafe(tag[:4])
        else:
            return None

    best: bytes | None = None
    while pos < len(tag):
        if major == 2:
            if pos + 6 > len(tag):
                break
            frame_id = tag[pos : pos + 3]
            if not _valid_frame_id(frame_id):
                break
            size = int.from_bytes(tag[pos + 3 : pos + 6], "big")
            header_size = 6
            payload = tag[pos + 6 : pos + 6 + size]
            if len(payload) < size:
                break
            if frame_id == b"PIC":
                parsed = _parse_apic(payload, 2)
                if parsed:
                    image, picture_type = parsed
                    if picture_type == 3:
                        return image
                    best = best or image
            pos += header_size + size
            continue

        if pos + 10 > len(tag):
            break
        frame_id = tag[pos : pos + 4]
        if not _valid_frame_id(frame_id):
            break
        raw_size = tag[pos + 4 : pos + 8]
        size = _synchsafe(raw_size) if major == 4 else int.from_bytes(raw_size, "big")
        if size < 0 or pos + 10 + size > len(tag):
            # Some ID3v2.4 writers store non-synchsafe frame sizes.
            if major == 4:
                alternative = int.from_bytes(raw_size, "big")
                if alternative > 0 and pos + 10 + alternative <= len(tag):
                    size = alternative
                else:
                    break
            else:
                break
        frame_flags = tag[pos + 9]
        header_size = 10
        payload = tag[pos + header_size : pos + header_size + size]
        if major == 4:
            if frame_flags & 0x4C:
                pos += header_size + size
                continue
            if frame_flags & 0x01 and len(payload) >= 4:
                payload = payload[4:]
            if frame_flags & 0x02 and not tag_unsync:
                payload = payload.replace(b"\xff\x00", b"\xff")
        elif frame_flags & 0xE0:
            pos += header_size + size
            continue
        if frame_id == b"APIC":
            parsed = _parse_apic(payload, major)
            if parsed:
                image, picture_type = parsed
                if picture_type == 3:
                    return image
                best = best or image
        pos += header_size + size
    return best


def _valid_frame_id(frame_id: bytes) -> bool:
    return bool(frame_id) and all(32 <= byte < 127 for byte in frame_id)


def _parse_apic(payload: bytes, major: int) -> tuple[bytes, int] | None:
    if len(payload) < 4:
        return None
    encoding = payload[0]
    if major == 2:
        if len(payload) < 6:
            return None
        picture_type = payload[4]
        pos = 5
    else:
        mime_end = payload.find(b"\x00", 1)
        if mime_end < 0 or mime_end + 2 > len(payload):
            return None
        picture_type = payload[mime_end + 1]
        pos = mime_end + 2
    image = _after_description(payload, pos, encoding)
    if image is None:
        return None
    if not _image_content_type(image):
        image = _find_image_magic(payload)
        if image is None:
            return None
    return image, picture_type


def _after_description(payload: bytes, pos: int, encoding: int) -> bytes | None:
    if encoding in (0, 3):
        end = payload.find(b"\x00", pos)
        if end < 0:
            return None
        pos = end + 1
    else:
        end = payload.find(b"\x00\x00", pos)
        if end < 0:
            return None
        pos = end + 2
    return payload[pos:] or None


def _find_image_magic(payload: bytes) -> bytes | None:
    for signature in (JPEG_SIGNATURE, PNG_SIGNATURE):
        index = payload.find(signature)
        if index >= 0:
            return payload[index:]
    return None


# -- MP4 / M4A ---------------------------------------------------------------


def _apply_atom_header(data: bytes, pos: int, end: int) -> tuple[bytes, int, int] | None:
    if pos + 8 > end:
        return None
    size = int.from_bytes(data[pos : pos + 4], "big")
    atom_type = data[pos + 4 : pos + 8]
    header_size = 8
    if size == 1:
        if pos + 16 > end:
            return None
        size = int.from_bytes(data[pos + 8 : pos + 16], "big")
        header_size = 16
    elif size == 0:
        size = end - pos
    if size < header_size or pos + size > end:
        return None
    return atom_type, pos + header_size, pos + size


def _extract_mp4(path: Path) -> bytes | None:
    try:
        with path.open("rb") as handle:
            file_size = handle.seek(0, 2)
            pos = 0
            moov: bytes | None = None
            while pos + 8 <= file_size:
                handle.seek(pos)
                header = handle.read(8)
                if len(header) < 8:
                    break
                size = int.from_bytes(header[:4], "big")
                atom_type = header[4:8]
                header_size = 8
                if size == 1:
                    large = handle.read(8)
                    if len(large) < 8:
                        break
                    size = int.from_bytes(large, "big")
                    header_size = 16
                elif size == 0:
                    size = file_size - pos
                if size < header_size or pos + size > file_size:
                    return None
                if atom_type == b"moov":
                    if size - header_size > MAX_MP4_MOOV_BYTES:
                        return None
                    handle.seek(pos + header_size)
                    moov = handle.read(size - header_size)
                    break
                pos += size
    except OSError:
        return None
    if not moov:
        return None
    return _find_mp4_cover(moov, 0, len(moov))


def _find_mp4_cover(data: bytes, start: int, end: int) -> bytes | None:
    pos = start
    while pos + 8 <= end:
        parsed = _apply_atom_header(data, pos, end)
        if parsed is None:
            return None
        atom_type, payload_start, atom_end = parsed
        if atom_type == b"covr":
            image = _read_mp4_covr(data, payload_start, atom_end)
            if image:
                return image
        elif atom_type in (b"udta", b"ilst"):
            image = _find_mp4_cover(data, payload_start, atom_end)
            if image:
                return image
        elif atom_type == b"meta":
            image = _find_mp4_cover(data, payload_start + 4, atom_end)
            if image:
                return image
        pos = atom_end
    return None


def _read_mp4_covr(data: bytes, start: int, end: int) -> bytes | None:
    pos = start
    while pos + 8 <= end:
        parsed = _apply_atom_header(data, pos, end)
        if parsed is None:
            return None
        atom_type, payload_start, atom_end = parsed
        if atom_type == b"data" and atom_end - payload_start >= 8:
            image = data[payload_start + 8 : atom_end]
            if _image_content_type(image):
                return image
        pos = atom_end
    return None


# -- FLAC --------------------------------------------------------------------


def _extract_flac(path: Path) -> bytes | None:
    try:
        with path.open("rb") as handle:
            if handle.read(4) != b"fLaC":
                return None
            while True:
                header = handle.read(4)
                if len(header) < 4:
                    return None
                is_last = bool(header[0] & 0x80)
                block_type = header[0] & 0x7F
                size = int.from_bytes(header[1:4], "big")
                if size > MAX_METADATA_BLOCK_BYTES:
                    return None
                block = handle.read(size)
                if len(block) < size:
                    return None
                if block_type == 6:
                    image = _parse_flac_picture(block)
                    if image:
                        return image
                if is_last:
                    return None
    except OSError:
        return None


def _parse_flac_picture(block: bytes) -> bytes | None:
    if len(block) < 32:
        return None
    pos = 4  # picture type
    mime_length = int.from_bytes(block[pos : pos + 4], "big")
    pos += 4
    if pos + mime_length + 4 > len(block):
        return None
    pos += mime_length
    description_length = int.from_bytes(block[pos : pos + 4], "big")
    pos += 4
    if pos + description_length + 20 > len(block):
        return None
    pos += description_length + 16
    data_length = int.from_bytes(block[pos : pos + 4], "big")
    pos += 4
    if pos + data_length > len(block):
        return None
    image = block[pos : pos + data_length]
    return image if _image_content_type(image) else None


# -- Placeholder -------------------------------------------------------------


def _placeholder(track: dict[str, Any]) -> bytes:
    artist = str(track.get("artist") or "").strip()
    title = str(track.get("title") or "").strip()
    display_text = f"{artist} - {title}".strip()
    initials_source = artist or title
    color_value = track.get("coverart_color")
    if color_value is not None:
        try:
            numeric = int(color_value) & 0xFFFFFF
            background = f"#{numeric:06x}"
            second = _shade(background, -0.45)
        except (TypeError, ValueError):
            background, second = _palette(display_text)
    else:
        background, second = _palette(display_text)
    initials = html.escape(_initials(initials_source))
    text_color = _text_color(background)
    svg = f"""<svg xmlns="http://www.w3.org/2000/svg" width="160" height="160" viewBox="0 0 160 160">
  <rect width="160" height="160" fill="{background}"/>
  <rect y="124" width="160" height="36" fill="{second}"/>
  <text x="80" y="93" text-anchor="middle" font-family="Space Grotesk, Segoe UI, Arial, sans-serif" font-size="58" font-weight="700" fill="{text_color}">{initials}</text>
</svg>"""
    return svg.encode("utf-8")


def _palette(display_text: str) -> tuple[str, str]:
    hash_value = 0
    for character in display_text:
        hash_value = (hash_value * 31 + ord(character)) & 0xFFFFFFFF
    return AVATAR_PALETTES[hash_value % len(AVATAR_PALETTES)]


def _initials(source: str) -> str:
    cleaned = re.sub(r"[^\w\s&.-]", " ", source, flags=re.UNICODE).replace("_", " ")
    words = [word for word in cleaned.split() if any(ch.isalnum() for ch in word)]
    if len(words) >= 2:
        initials = f"{words[0][0]}{words[1][0]}"
    elif words:
        initials = words[0][:2]
    else:
        initials = "?"
    return initials.upper()


def _shade(color: str, amount: float) -> str:
    raw = color.lstrip("#")
    red, green, blue = (int(raw[index : index + 2], 16) for index in (0, 2, 4))

    def adjust(channel: int) -> int:
        if amount >= 0:
            return round(channel + (255 - channel) * amount)
        return round(channel * (1 + amount))

    return f"#{adjust(red):02x}{adjust(green):02x}{adjust(blue):02x}"


def _text_color(background: str) -> str:
    paper = "#F4F0E8"
    ink = "#161514"
    luminance = _relative_luminance(background)
    paper_contrast = _contrast(paper, luminance)
    ink_contrast = _contrast(ink, luminance)
    return paper if paper_contrast >= ink_contrast else ink


def _relative_luminance(color: str) -> float:
    raw = color.lstrip("#")
    channels = [int(raw[index : index + 2], 16) / 255 for index in (0, 2, 4)]
    linear = [
        value / 12.92 if value <= 0.04045 else ((value + 0.055) / 1.055) ** 2.4
        for value in channels
    ]
    return 0.2126 * linear[0] + 0.7152 * linear[1] + 0.0722 * linear[2]


def _contrast(color: str, luminance: float) -> float:
    color_luminance = _relative_luminance(color)
    lighter = max(color_luminance, luminance)
    darker = min(color_luminance, luminance)
    return (lighter + 0.05) / (darker + 0.05)
