"""CRC16 calculation algorithms tailored to KKL / Yunmu BLE devices."""
from __future__ import annotations


def compute_kkl_crc16(data: bytes | bytearray, init_val: int, poly: int) -> int:
    """Calculate CRC16 using KKL dynamic seed (init_val) and dynamic polynomial (poly).

    Matches the exact implementation from utils/ble.js function U(e, n):
    function U(e, n) {
        var t = h[e];
        for (var c = 0; c < n.length; c++) {
            t ^= 255 & n[c];
            for (var s = 0; s < 8; s++) {
                (1 & t) > 0 ? (t >>= 1, t ^= p[e]) : t >>= 1;
            }
        }
        return t;
    }
    """
    crc = init_val & 0xFFFF
    for byte in data:
        crc ^= (byte & 0xFF)
        for _ in range(8):
            if crc & 1:
                crc = (crc >> 1) ^ (poly & 0xFFFF)
            else:
                crc >>= 1
    return crc & 0xFFFF


def derive_mac_params(mac: str) -> tuple[int, int, int]:
    """Derive XOR mask (b), CRC initial seed (h), and CRC polynomial (p) from MAC address.

    MAC address format: '25:12:15:04:C4:B3' or '25121504C4B3'.
    Matches utils/ble.js:
        b[e] = sum(MAC_bytes) & 0xFF
        h[e] = (mac[5] + mac[4] + 10) & 0xFFFF
        p[e] = (((mac[5] + 11) << 8) | mac[4]) & 0xFFFF
    """
    clean_mac = mac.replace(":", "").replace("-", "").strip().upper()
    if len(clean_mac) != 12:
        raise ValueError(f"Invalid MAC address format: {mac}")

    mac_bytes = [int(clean_mac[i : i + 2], 16) for i in range(0, 12, 2)]

    xor_mask = sum(mac_bytes) & 0xFF
    crc_init = (mac_bytes[5] + mac_bytes[4] + 10) & 0xFFFF
    crc_poly = (((mac_bytes[5] + 11) << 8) | mac_bytes[4]) & 0xFFFF

    return xor_mask, crc_init, crc_poly


def parse_mac_from_local_name(local_name: str, prefix: str = "YUNM") -> str | None:
    """Extract MAC address from BLE advertised local name.

    In KKL BLE devices, local_name is 'YUNM' + reverse MAC hex (e.g., 'YUNMB3C404151225').
    Reverse hex 'B3C404151225' -> '25:12:15:04:C4:B3'.
    """
    if not local_name or not local_name.upper().startswith(prefix.upper()):
        return None

    hex_part = local_name[len(prefix) :].strip().upper()
    if len(hex_part) != 12:
        return None

    # Reverse pairs: B3 C4 04 15 12 25 -> 25 12 15 04 C4 B3
    pairs = [hex_part[i : i + 2] for i in range(0, 12, 2)]
    reversed_pairs = pairs[::-1]
    return ":".join(reversed_pairs)
