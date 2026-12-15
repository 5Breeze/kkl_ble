"""Frame building, parsing, packet chunking and AES crypto for KKL BLE."""
from __future__ import annotations

import logging
import os
from typing import Final

from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes

from .crc import compute_kkl_crc16, derive_mac_params

_LOGGER = logging.getLogger(__name__)

# Standard frame headers
HEADER_MODE1: Final = bytes([0xEC, 0xED])  # 236, 237
HEADER_MODE2: Final = bytes([0xCE, 0xDE])  # 206, 222
HEADER_MODE3: Final = bytes([0xCE, 0xDE])  # 206, 222
HEADER_DEFAULT: Final = bytes([0x93, 0x92])  # 147, 146
HEADER_OPEN: Final = bytes([0xF0, 0x0F])  # 240, 15


def pad_tx_buffer(payload: bytes | bytearray) -> bytes:
    """Pad buffer with length prefix and 16-byte alignment.

    Matches utils/ble.js function T(e):
        n[0] = e.length >> 8 & 255
        n[1] = e.length & 255
        append payload
        pad to 16-byte multiple with 0x00
    """
    length = len(payload)
    buf = bytearray([length >> 8 & 0xFF, length & 0xFF])
    buf.extend(payload)
    total_len = len(buf)
    if total_len % 16 != 0:
        pad_size = 16 * ((total_len // 16) + 1) - total_len
        buf.extend(b"\x00" * pad_size)
    return bytes(buf)


def aes_ecb_encrypt(key: bytes, data: bytes) -> bytes:
    """AES-128 ECB mode encryption without auto-padding (pre-padded)."""
    cipher = Cipher(algorithms.AES(key), modes.ECB())
    encryptor = cipher.encryptor()
    return encryptor.update(data) + encryptor.finalize()


def aes_ecb_decrypt(key: bytes, data: bytes) -> bytes:
    """AES-128 ECB mode decryption."""
    cipher = Cipher(algorithms.AES(key), modes.ECB())
    decryptor = cipher.decryptor()
    return decryptor.update(data) + decryptor.finalize()


def derive_aes_tx_key(mac: str, key_seed: int = 0) -> tuple[bytes, bytes]:
    """Derive 16-byte AES-ECB encryption key and 10 random bytes.

    Matches utils/ble.js function inside Be(e, n):
        key[0..5] = mac_bytes[0..5]
        key[6..15] = 10 random bytes
        key = key XOR key_seed (4-byte loop)
    """
    clean_mac = mac.replace(":", "").replace("-", "").strip().upper()
    mac_bytes = [int(clean_mac[i : i + 2], 16) for i in range(0, 12, 2)]

    seed_bytes = [
        (key_seed >> 24) & 0xFF,
        (key_seed >> 16) & 0xFF,
        (key_seed >> 8) & 0xFF,
        key_seed & 0xFF,
    ]

    rand_10 = list(os.urandom(10))
    key_16 = mac_bytes + rand_10

    for i in range(16):
        key_16[i] ^= seed_bytes[i % 4]

    return bytes(key_16), bytes(rand_10)


def encrypt_payload_v2(mac: str, payload: bytes, key_seed: int = 0) -> bytes:
    """Encrypt payload using AES-128 ECB with interleaved random key.

    Matches utils/ble.js function inside Be(e, n):
        Pads data via T(payload)
        Encrypts via AES-ECB
        Interleaves 10 random key bytes into the beginning of ciphertext
    """
    key, rand_key = derive_aes_tx_key(mac, key_seed)
    padded = pad_tx_buffer(payload)
    ciphertext = aes_ecb_encrypt(key, padded)

    # Interleave 10 random bytes with first 10 ciphertext bytes
    result = bytearray()
    c_idx = 0
    r_idx = 0
    for _ in range(len(ciphertext) + len(rand_key)):
        if r_idx < len(rand_key):
            if len(result) % 2 == 1:
                result.append(rand_key[r_idx])
                r_idx += 1
            else:
                result.append(ciphertext[c_idx])
                c_idx += 1
        else:
            result.append(ciphertext[c_idx])
            c_idx += 1

    return bytes(result)


def decrypt_rx_payload(mac: str, payload: bytes, key_seed: int = 0) -> bytes:
    """Decrypt received payload with dynamic RX key.

    Matches utils/ble.js function Y(e, n).
    """
    if len(payload) < 20:
        return payload

    clean_mac = mac.replace(":", "").replace("-", "").strip().upper()
    mac_bytes = [int(clean_mac[i : i + 2], 16) for i in range(0, 12, 2)]

    seed_bytes = [
        (key_seed >> 24) & 0xFF,
        (key_seed >> 16) & 0xFF,
        (key_seed >> 8) & 0xFF,
        key_seed & 0xFF,
    ]

    # De-interleave key and ciphertext
    key_arr = mac_bytes + [0] * 10
    ct_arr = bytearray()
    k_idx = 6
    toggle = False

    for b in payload:
        if k_idx < 16:
            if toggle:
                toggle = False
                key_arr[k_idx] = b
                k_idx += 1
            else:
                toggle = True
                ct_arr.append(b)
        else:
            ct_arr.append(b)

    for i in range(16):
        key_arr[i] ^= seed_bytes[i % 4]

    decrypted = aes_ecb_decrypt(bytes(key_arr), bytes(ct_arr))
    if len(decrypted) < 2:
        return bytes(decrypted)

    orig_len = (decrypted[0] << 8) | decrypted[1]
    return bytes(decrypted[2 : 2 + orig_len])


def create_long_frame(
    mac: str,
    payload: bytes | bytearray,
    mode: int = 1,
) -> bytes:
    """Construct full KKL BLE Long Packet frame with header, CRC16, and XOR mask.

    Matches utils/ble.js function fe(e, n, t):
    1. Select header based on mode (1 -> [236, 237], 2/3 -> [206, 222], other -> [147, 146])
    2. Place length field [len >> 8, len & 0xFF]
    3. Append payload
    4. Compute CRC16 on payload
    5. Append CRC16 [crc >> 8, crc & 0xFF]
    6. XOR every byte in frame with b = sum(MAC) & 0xFF
    """
    xor_mask, crc_init, crc_poly = derive_mac_params(mac)

    if mode == 1:
        header = HEADER_MODE1
    elif mode in (2, 3):
        header = HEADER_MODE2
    else:
        header = HEADER_DEFAULT

    payload_len = len(payload)
    frame = bytearray()
    frame.extend(header)
    frame.append((payload_len >> 8) & 0xFF)
    frame.append(payload_len & 0xFF)
    frame.extend(payload)

    crc = compute_kkl_crc16(payload, crc_init, crc_poly)
    frame.append((crc >> 8) & 0xFF)
    frame.append(crc & 0xFF)

    # Apply XOR mask to every byte in the frame
    for i in range(len(frame)):
        frame[i] ^= xor_mask

    return bytes(frame)


def chunk_frame(frame: bytes | bytearray, chunk_size: int = 20) -> list[bytes]:
    """Split full frame into chunks for BLE transmission (default 20 bytes)."""
    return [bytes(frame[i : i + chunk_size]) for i in range(0, len(frame), chunk_size)]


KNOWN_HEADERS: Final = (
    HEADER_MODE1,
    HEADER_MODE2,
    HEADER_DEFAULT,
    HEADER_OPEN,
)


class FrameReassembler:
    """Stateful reassembler for incoming BLE notification chunks."""

    def __init__(self, mac: str, mode: int = 1, key_seed: int = 0) -> None:
        """Initialize reassembler for a specific device MAC."""
        self.mac = mac
        self.mode = mode
        self.key_seed = key_seed
        self.xor_mask, self.crc_init, self.crc_poly = derive_mac_params(mac)

        if mode == 1:
            self.expected_header = HEADER_MODE1
        elif mode in (2, 3):
            self.expected_header = HEADER_MODE2
        else:
            self.expected_header = HEADER_DEFAULT

        self._buffer = bytearray()
        self._expected_payload_len: int | None = None
        self._current_header: bytes | None = None

    def reset(self) -> None:
        """Reset reassembly buffer state."""
        self._buffer.clear()
        self._expected_payload_len = None
        self._current_header = None

    def push_chunk(self, chunk: bytes | bytearray) -> bytes | None:
        """Process incoming chunk. Returns full payload when complete, or None."""
        if not chunk:
            return None

        raw_b = bytes(chunk)
        if raw_b.startswith(b"\xca\xc4") and 16 <= len(raw_b) <= 20:
            # Single-chunk V5 raw telemetry format (e.g. 04A5)
            return raw_b

        # Treat notifications as a byte stream. Duplicate callbacks can deliver
        # first/first/last/last; dropping the whole buffer on a bad CRC loses
        # the second valid header and makes every subsequent query time out.
        self._buffer.extend(b ^ self.xor_mask for b in chunk)
        while len(self._buffer) >= 2:
            if bytes(self._buffer[:2]) not in KNOWN_HEADERS:
                del self._buffer[0]
                continue
            if len(self._buffer) < 4:
                return None
            payload_len = int.from_bytes(self._buffer[2:4], "big")
            # Meter replies are small; bound bogus lengths after lost bytes.
            if payload_len > 4096:
                del self._buffer[0]
                continue
            total_required = payload_len + 6
            if len(self._buffer) < total_required:
                return None
            full_frame = bytes(self._buffer[:total_required])
            payload = self._validate_and_extract_payload(full_frame)
            if payload is not None:
                del self._buffer[:total_required]
                return payload
            # Search again rather than throwing away a nested valid header.
            del self._buffer[0]
        return None

    def _validate_and_extract_payload(self, frame: bytes) -> bytes | None:
        """Validate CRC16 and extract payload."""
        if len(frame) < 6:
            return None

        payload_len = (frame[2] << 8) | frame[3]
        payload = frame[4 : 4 + payload_len]
        received_crc = (frame[4 + payload_len] << 8) | frame[5 + payload_len]

        computed_crc = compute_kkl_crc16(payload, self.crc_init, self.crc_poly)
        if computed_crc != received_crc:
            _LOGGER.warning(
                "CRC mismatch for %s: computed 0x%04X != received 0x%04X",
                self.mac,
                computed_crc,
                received_crc,
            )
            return None

        if frame[:2] == HEADER_MODE2 and self.mode == 2:
            try:
                return decrypt_rx_payload(self.mac, payload, self.key_seed)
            except Exception as err:
                _LOGGER.error("Failed to decrypt RX payload: %s", err)
                return payload

        return payload
