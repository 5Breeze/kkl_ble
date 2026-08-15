"""Yunmu / KKL Cloud API bridge for optional cloud-assisted command translation and diagnostics."""
from __future__ import annotations

import base64
import hashlib
import json
import logging
import os
import time
from typing import Any

from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes

_LOGGER = logging.getLogger(__name__)

DEFAULT_CLOUD_HOST = "https://mqtt.iyunmu.com"
CLOUD_API_BLE_COMMAND = f"{DEFAULT_CLOUD_HOST}/api/v1/bleCommandV1"
CLOUD_API_INIT = f"{DEFAULT_CLOUD_HOST}/api/v1/yunmuInit"


def compute_cloud_sign(access_key: str, msg: list[int] | bytes, timestamp: int, sn: str) -> str:
    """Compute HMAC/SHA256 signature for Yunmu cloud packet verification.

    Matches utils/sign.js getSign:
        p = reverse(msg_hex) + timestamp + access_key + sn[2:] + hex(timestamp)
        sign = base64(sha256(p.upper()))
    """
    sn_suffix = sn[2:] if len(sn) > 2 else sn
    ts_hex = hex(timestamp)[2:]

    if isinstance(msg, bytes):
        msg_list = list(msg)
    else:
        msg_list = list(msg)

    # Reverse and map to 2-digit hex
    msg_hex = "".join(f"{b:02x}" for b in reversed(msg_list))
    plain_str = f"{msg_hex}{timestamp}{access_key}{sn_suffix}{ts_hex}".upper()

    sha256_hash = hashlib.sha256(plain_str.encode("utf-8")).hexdigest().upper()
    return base64.b64encode(sha256_hash.encode("utf-8")).decode("utf-8")


def derive_cloud_aes_key(user: str, passwd: str, sn: str, timestamp: int) -> bytes:
    """Derive 32-byte AES key for cloud request payload encryption.

    Matches utils/net.js function D(t, e, a, s):
        r = passwd + hex(timestamp) + user + sn[2:] + hex(timestamp)
        key_hex = sha256(r.upper()).upper()
    """
    sn_suffix = sn[2:] if len(sn) > 2 else sn
    ts_hex = hex(timestamp)[2:]
    r_str = f"{passwd}{ts_hex}{user}{sn_suffix}{ts_hex}".upper()
    key_hex = hashlib.sha256(r_str.encode("utf-8")).hexdigest().upper()
    return bytes.fromhex(key_hex)


def encrypt_cloud_payload(key: bytes, plaintext: str) -> str:
    """Encrypt payload using AES-CBC with random 16-byte IV and PKCS7 padding.

    Matches utils/net.js function U(t, e).
    """
    iv = os.urandom(16)
    data = plaintext.encode("utf-8")
    pad_len = 16 - (len(data) % 16)
    padded_data = data + bytes([pad_len] * pad_len)

    cipher = Cipher(algorithms.AES(key), modes.CBC(iv))
    encryptor = cipher.encryptor()
    ciphertext = encryptor.update(padded_data) + encryptor.finalize()

    # Interleave IV with ciphertext (utils/net.js function c)
    interleaved = bytearray()
    iv_len = len(iv)
    ct_len = len(ciphertext)
    for i in range(ct_len):
        if i < iv_len:
            interleaved.append(iv[i])
        interleaved.append(ciphertext[i])

    hex_str = interleaved.hex()
    return base64.b64encode(hex_str.encode("utf-8")).decode("utf-8")


def decrypt_cloud_payload(key: bytes, ciphertext_b64: str) -> str:
    """Decrypt payload using AES-CBC with extracted IV.

    Matches utils/net.js function F(t, e).
    """
    hex_str = base64.b64decode(ciphertext_b64.encode("utf-8")).decode("utf-8")
    interleaved = bytes.fromhex(hex_str)

    iv = bytearray()
    ciphertext = bytearray()
    total_len = len(interleaved)
    for i in range(total_len):
        if i % 2 == 0 and (i // 2) < 16:
            iv.append(interleaved[i])
        else:
            ciphertext.append(interleaved[i])

    cipher = Cipher(algorithms.AES(key), modes.CBC(bytes(iv)))
    decryptor = cipher.decryptor()
    padded_plaintext = decryptor.update(bytes(ciphertext)) + decryptor.finalize()

    pad_len = padded_plaintext[-1]
    if pad_len < 1 or pad_len > 16:
        raise ValueError("Invalid padding in cloud response")

    return padded_plaintext[:-pad_len].decode("utf-8")


class KKLCloudClient:
    """Yunmu Sesame Cloud API Client for token renewal, auto-discovery, and telemetry retrieval."""

    BASE_URL = "https://sesame.iyunmu.com"
    MQTT_URL = "https://mqtt.iyunmu.com"

    def __init__(self, token: str) -> None:
        """Initialize the cloud client."""
        # Strip 'Bearer ' if user entered it
        clean_token = token.strip()
        if clean_token.lower().startswith("bearer "):
            clean_token = clean_token[7:].strip()
        self.token = clean_token
        self._last_refresh: float = 0.0
        self._device_map: dict[str, dict[str, Any]] = {}

    @property
    def headers(self) -> dict[str, str]:
        """HTTP headers matching the WeChat miniprogram."""
        return {
            "Authorization": f"Bearer {self.token}",
            "Terminal-Type": "innerH5",
            "Applet": "2",
            "Content-Type": "application/json;charset=UTF-8",
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/132.0.0.0 Safari/537.36 MicroMessenger/7.0.20.1781(0x6700143B) NetType/WIFI MiniProgramEnv/Windows",
            "Referer": "https://servicewechat.com/wx69980405ad3c47f6/33/page-frame.html",
        }

    async def async_refresh_token(self, session: Any, label: str = "") -> bool:
        """Refresh JWT token expiry to keep it permanently valid (auto 30-day extension)."""
        now = time.time()
        # Only refresh if at least 1 day has passed since last refresh
        if now - self._last_refresh < 86400:
            return True

        url = f"{self.BASE_URL}/admin/token/refresh/"
        try:
            async with session.get(url, headers=self.headers, timeout=10) as resp:
                if resp.status == 200:
                    data = await resp.json()
                    if data.get("code") == 200:
                        self._last_refresh = now
                        dev_label = label or self.token[:12]
                        _LOGGER.info(
                            "Successfully refreshed KKL cloud token for %s. Next expiry in %s seconds",
                            dev_label,
                            data.get("data", {}).get("exp"),
                        )
                        return True
                    else:
                        _LOGGER.warning("Token refresh returned code %s: %s", data.get("code"), data.get("msg"))
                elif resp.status == 401:
                    _LOGGER.error("KKL Cloud Token is invalid or expired (401 Unauthorized)")
        except Exception as err:
            _LOGGER.warning("Error refreshing KKL cloud token: %s", err)
        return False

    async def async_get_user_devices(self, session: Any) -> list[dict[str, Any]]:
        """Fetch list of all devices bound to the user account."""
        await self.async_refresh_token(session)
        url = f"{self.BASE_URL}/device/devicetouser/basicDetail/"
        try:
            async with session.get(url, headers=self.headers, timeout=10) as resp:
                if resp.status == 200:
                    res_json = await resp.json()
                    if res_json.get("code") == 200:
                        devices = res_json.get("data", {}).get("results", [])
                        for dev in devices:
                            dev_mac = (dev.get("mac") or "").upper()
                            dev_sn = dev.get("sn")
                            if dev_mac:
                                self._device_map[dev_mac] = dev
                            if dev_sn:
                                self._device_map[dev_sn] = dev
                        if len(devices) == 1:
                            self._device_map["__default__"] = devices[0]
                        return devices
        except Exception as err:
            _LOGGER.debug("Error fetching user device list from KKL cloud: %s", err)
        return []

    async def async_resolve_device_metadata(self, session: Any, mac: str) -> dict[str, Any] | None:
        """Resolve full device metadata dictionary from MAC address."""
        clean_mac = mac.upper()
        if clean_mac not in self._device_map:
            await self.async_get_user_devices(session)
        return self._device_map.get(clean_mac) or self._device_map.get("__default__")

    async def async_resolve_sn(self, session: Any, mac: str, fallback_sn: str | None = None) -> str:
        """Automatically resolve the official SN (e.g. KK0425CFC4B3) from MAC address."""
        dev_info = await self.async_resolve_device_metadata(session, mac)
        if dev_info and dev_info.get("sn"):
            return str(dev_info["sn"])

        return fallback_sn or mac.upper().replace(":", "")

    async def async_fetch_sync_bytecode(self, session: Any, sn: str) -> list[int] | None:
        """Fetch signed sync bytecode for the device from cloud backend."""
        if not sn or not sn.startswith("KK"):
            return None

        # 1. Call syncSocketData
        sync_url = f"{self.BASE_URL}/device/v3/syncSocketData/"
        try:
            async with session.post(sync_url, headers=self.headers, json={"sn": sn, "BLE": True}, timeout=10) as resp:
                if resp.status == 200:
                    res_json = await resp.json()
                    if res_json.get("code") == 200:
                        signed_cmd = res_json.get("data", {}).get("data", {})
                        if signed_cmd:
                            now = int(time.time())
                            user_key = "6OWecDXLEbizoL3kJgEPEVAxnpinQufR"
                            passwd_key = "N6t6je3c669aA5gYOMmA9ADUW6bVnPno"
                            aes_key = derive_cloud_aes_key(user_key, passwd_key, sn, now)

                            req_data = {
                                "cmdType": signed_cmd.get("cmdType"),
                                "ver": signed_cmd.get("ver", "1"),
                                "params": signed_cmd.get("params", {}),
                                "isRes": 0,
                                "access_key": signed_cmd.get("access_key"),
                                "timeStamp": signed_cmd.get("timeStamp"),
                                "sign": signed_cmd.get("sign"),
                                "devCode": [],
                                "macList": [],
                                "sn": sn,
                                "test": False,
                                "noCheck": 0,
                                "callback": signed_cmd.get("callback"),
                            }

                            ciphertext = encrypt_cloud_payload(aes_key, json.dumps(req_data))
                            url = f"{self.MQTT_URL}/api/v1/bleCommandV1"
                            ble_headers = {
                                "content-type": "application/json",
                                "x-api-key": user_key,
                                "x-api-secret": passwd_key,
                                "x-api-timestamp": str(now),
                                "x-api-sn": sn,
                                "version": "5",
                                "platform": "WX",
                            }

                            async with session.post(url, json={"ciphertext": ciphertext}, headers=ble_headers, timeout=10) as ble_resp:
                                if ble_resp.status == 200:
                                    ble_json = await ble_resp.json()
                                    if ble_json.get("code") == 200:
                                        dec = decrypt_cloud_payload(aes_key, ble_json["data"]["ciphertext"])
                                        dec_json = json.loads(dec)
                                        code_str = dec_json.get("code")
                                        tx_id = int(dec_json.get("txMsgId", 0))
                                        if code_str:
                                            chunks = [code_str[i:i+3] for i in range(0, len(code_str), 3)]
                                            chunks.reverse()
                                            return [(int(c, 16) - tx_id) & 0xFF for c in chunks]
        except Exception as err:
            _LOGGER.debug("Error fetching sync bytecode for %s: %s", sn, err)
        return None

    async def async_fetch_socket_data(self, session: Any, sn: str, mac: str | None = None) -> dict[str, Any] | None:
        """Fetch real-time socket telemetry metrics directly from cloud detail endpoint."""
        await self.async_refresh_token(session)

        target_sn = sn
        if (not target_sn or target_sn == mac or not target_sn.startswith("KK")) and mac:
            target_sn = await self.async_resolve_sn(session, mac, fallback_sn=sn)

        url = f"{self.BASE_URL}/device/detail/?sn={target_sn}"
        try:
            async with session.get(url, headers=self.headers, timeout=10) as resp:
                if resp.status == 200:
                    res_json = await resp.json()
                    if res_json.get("code") == 200:
                        data = res_json.get("data", {})
                        socket_cfg = data.get("socketCfg", {})
                        is_onoff = data.get("is_onoff")
                        is_online = data.get("is_online", True)
                        dev_pin = data.get("pin")

                        return {
                            "sn": target_sn,
                            "pin": dev_pin,
                            "is_on": is_onoff if is_onoff is not None else False,
                            "voltage": float(socket_cfg.get("voltage") or 0.0),
                            "current": float(socket_cfg.get("current") or 0.0),
                            "power": float(socket_cfg.get("power") or 0.0),
                            "power_factor": float(socket_cfg.get("power_factor") or 0.0),
                            "energy": float(socket_cfg.get("use_value") or 0.0),
                            "duration": int(socket_cfg.get("use_time") or 0) * 60,  # minutes to seconds
                            "cost": float(socket_cfg.get("use_amount") or 0.0),
                            "unit_price": float(socket_cfg.get("unit_price") or 0.6),
                            "power_limit": int(socket_cfg.get("power_limit") or 2500),
                            "is_online": is_online,
                        }
                    else:
                        _LOGGER.debug("Cloud detail query for SN %s returned code %s: %s", target_sn, res_json.get("code"), res_json.get("msg"))
        except Exception as err:
            _LOGGER.debug("Error querying KKL device detail from cloud: %s", err)
        return None
