# KKL BLE - Home Assistant Integration

[![hacs_badge](https://img.shields.io/badge/HACS-Custom-41BDF5.svg)](https://github.com/hacs/integration)
[![HA Version](https://img.shields.io/badge/Home%20Assistant-2024.4%2B-blue.svg)](https://www.home-assistant.io/)
[![IoT Class](https://img.shields.io/badge/IoT%20Class-Local%20Polling-brightgreen.svg)](https://www.home-assistant.io/blog/2016/02/12/classifying-the-internet-of-things/#classifiers)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

[English](README.md) | [繁體中文](README_zh.md)

<img src="https://github.com/wescom-code/kkl_ble/blob/ddb1cec69266962329cc6cd905189f0629956760/custom_components/kkl_ble/brand/icon.png" style="height:128px;" />

Home Assistant custom integration for **KKL / Yunmu (控控樂)** Bluetooth Smart Power Metering Sockets (**YM-S1-BE**, **YM-S1-BES**).

Operates **100% locally and offline via BLE (Bluetooth Low Energy)** with zero cloud dependency, no WeChat miniprogram token requirement, sub-second polling speed, and full support for ESPHome Bluetooth Proxies.

<p>
  <img src="https://github.com/user-attachments/assets/5ea5bb62-86cb-404d-b385-c478491172bf" height="128" />
  <img src="https://github.com/user-attachments/assets/fa6d363f-46fa-4748-aaee-d99829de7104" height="128" />
</p>

---

## 🌟 Key Features

* **100% Local & Cloud-Free**:
  * Communicates directly with sockets over BLE.
  * No external internet connection, WeChat credentials, or cloud servers required.
* **Universal Adaptive Protocol Engine (Probe & Lock-on)**:
  * Automatically discovers, negotiates, and locks onto the device's native protocol:
    * **Mode 1 V5 (Encrypted Long Frame)**: `0xEC, 0xED` header, MAC-derived XOR mask + CRC16 seed (`YM-S1-BES V5`).
    * **Mode 1 V4 (Encrypted Long Frame)**: `YM-S1-BES V4`.
    * **Raw V5 (Plaintext Short Frame)**: `0xCA, 0xC4` header, 18-byte format (`YM-S1-BE V5`).
  * **Working Frame Persistence**: Caches the negotiated working frame into configuration data, enabling instant (~100ms) reconnection upon Home Assistant restart without re-probing.
* **High RF Resilience for Bluetooth Proxies**:
  * **Dual-Tier Timeout Engine**: 3.5s for cached working frames (accommodating Wi-Fi proxy jitter) and 2-attempt 1.5s probing (filtering out single-packet RF drops).
  * **Keep-Alive Architecture**: Avoids rapid disconnects and reconnects, preventing GATT Error `-2` on ESPHome proxies.
  * **Transient Drop Tolerance**: Dynamic miss threshold ensures entities do not flicker to `unavailable` during temporary RF packet loss.
* **Comprehensive Real-Time Telemetry & Energy Dashboard Ready**:
  * Reports Voltage (V), Current (A), Active Power (W), Power Factor, Cumulative Energy (kWh), Accumulated Cost, Duration (min), CO₂ Emissions (kg), and RSSI (dBm).
  * Energy sensor configured as `total_increasing`, seamlessly integrating with the official **Home Assistant Energy Dashboard**.
* **Diagnostic Sensor: Decoding Mode (`protocol_mode`)**:
  * Real-time visibility into the locked protocol family (`Mode 1 V5`, `Mode 1 V4`, `Raw V5`), header signatures, and encryption attributes.
* **Device Control & Safety**:
  * Relay power switch.
  * Power-on status selector (`Always Off`, `Always On`, `Restore Previous State`).
  * Overload alarm limit (W) and electricity unit price configuration.
  * Action buttons: Sync Data, Reset Energy, Reset Time, Reset Cost, Reset All.
* **Streamlined Modern Configuration UI**:
  * Native Home Assistant `NumberSelector` for polling interval (seconds).
  * Advanced/optional fields (SN, Token, PIN) organized in a native collapsible section, default-collapsed for clean zero-cloud setup.
  * Native `Bluetooth:` device registry connection linking directly to the Home Assistant Bluetooth Advertisement Monitor.

<div>
  <img src="https://github.com/user-attachments/assets/ffbb48fc-a79c-43e0-9094-cb486b2497f5" alt="HA Screenshot 1" height="720" />
</div>

---

## 🔌 Supported Hardware

| Model | Hardware Version | Protocol Mode | Packet Length | Encryption |
| :--- | :---: | :---: | :---: | :--- |
| **YM-S1-BES** | V5 | Mode 1 V5 | 38 Bytes | XOR Mask + CRC16 |
| **YM-S1-BES** | V4 | Mode 1 V4 | 38 Bytes | XOR Mask + CRC16 |
| **YM-S1-BE** | V5 | Raw V5 | 18 Bytes | Plaintext |

> Sockets broadcast BLE advertisement packets with local name starting with `YUNM`.

---

## 📦 Installation

### Method 1: HACS (Recommended)

1. Open **HACS** in your Home Assistant instance.
2. Click the three dots in the top right corner and select **Custom repositories**.
3. Add the repository URL and choose category **Integration**.
4. Search for **KKL BLE** and click **Download**.
5. Restart Home Assistant.

### Method 2: Manual Installation

1. Download the latest release from the repository.
2. Copy the `custom_components/kkl_ble` directory into your Home Assistant `<config_dir>/custom_components/` folder.
3. Ensure the folder structure is:
   ```text
   config/
   └── custom_components/
       └── kkl_ble/
           ├── __init__.py
           ├── manifest.json
           ├── config_flow.py
           ├── coordinator.py
           ├── sensor.py
           ├── switch.py
           ├── button.py
           ├── number.py
           ├── select.py
           ├── const.py
           ├── protocol/
           └── translations/
   ```
4. Restart Home Assistant.

---

## ⚙️ Configuration

### 1. Bluetooth Discovery (Automatic)

When your KKL socket is powered on and within range of Home Assistant or an ESPHome Bluetooth Proxy:
1. Go to **Settings** > **Devices & Services**.
2. Home Assistant will automatically discover the socket as **KKL Socket XXXX**.
3. Click **Configure**.
4. Confirm the setup dialog:
   * **Data Polling Interval (seconds)**: Default is `30`s (recommended: `10`–`60`s).
   * **Optional Settings (Collapsed by default)**:
     * **Device Serial Number (SN)**: Optional (e.g., `KK00264IEXXX`). Only used to display the official SN on the device card. Leave empty to identify by MAC.
     * **WeChat Miniprogram Token**: Optional. Leave empty for 100% local BLE operation.
     * **PIN Code**: Not used for power sockets; leave empty.
5. Click **Submit**.

### 2. Manual Configuration

If discovery does not pop up automatically:
1. Go to **Settings** > **Devices & Services** > **Add Integration**.
2. Search for **KKL BLE**.
3. Select your device from the discovered BLE devices dropdown, or choose **Manually enter MAC address**.
4. Enter the 12-digit MAC address (e.g. `26:04:18:00:XX:XX`) and submit.

### 3. Modifying Options

Click **Configure** on the KKL BLE integration card at any time to adjust the polling interval or optional metadata.

---

## 📊 Entities & Sensors

### Measurements & States

| Entity | Domain | Category | Description |
| :--- | :--- | :---: | :--- |
| **Outlet Switch** | `switch` | - | Toggle socket relay on / off |
| **Voltage** | `sensor` | - | Real-time AC voltage (V) |
| **Current** | `sensor` | - | Real-time AC current (A) |
| **Power** | `sensor` | - | Real-time active power (W) |
| **Power Factor** | `sensor` | - | Power factor (0.00 – 1.00) |
| **Cumulative Energy** | `sensor` | - | Total accumulated energy (kWh) *(Energy Dashboard compatible)* |
| **Accumulated Cost** | `sensor` | - | Total cost calculated by electricity unit price |
| **Accumulated Duration** | `sensor` | Diagnostic | Total powered-on duration (minutes) |
| **CO₂ Emission** | `sensor` | - | Estimated carbon emissions (kg) |
| **Signal Strength (RSSI)** | `sensor` | Diagnostic | BLE signal strength in dBm |
| **Decoding Mode** | `sensor` | Diagnostic | Active negotiated protocol mode & framing attributes |

### Controls & Configuration

| Entity | Domain | Category | Description |
| :--- | :--- | :---: | :--- |
| **Power-On Status** | `select` | Config | Relay behavior upon power restoration (`Off`, `On`, `Restore`) |
| **Electricity Price** | `number` | Config | Unit price per kWh for cost calculation |
| **Power Limit** | `number` | Config | Overload threshold (W) |
| **Inching Time** | `number` | Config | Auto-shutoff timer after being switched on |
| **Sync Data** | `button` | Diagnostic (Disabled) | Trigger an immediate manual BLE poll (disabled by default) |
| **Clear Energy** | `button` | Diagnostic | Reset accumulated energy counter to 0 |
| **Clear Time** | `button` | Diagnostic | Reset accumulated timer counter to 0 |
| **Clear Cost** | `button` | Diagnostic | Reset accumulated cost counter to 0 |
| **Clear All** | `button` | Diagnostic | Reset all cumulative statistics to 0 |

---

## ❓ Frequently Asked Questions (FAQ)

### Q: Do I need a WeChat Token, Serial Number, or PIN?
**No.** For metering sockets, all three fields can be left completely empty.
* **WeChat Token**: Only used if you want background cloud queries to Yunmu's MQTT API. Leaving it empty runs the integration in **100% pure local offline BLE mode**.
* **Serial Number (SN)**: Only used for visual display on the HA Device Info card. Local BLE framing encryption is derived from the hardware MAC address, not the SN.
* **PIN**: Power metering sockets do not use PIN authentication.

### Q: How do I connect via an ESPHome Bluetooth Proxy?
No special configuration is required! As long as you have an ESPHome device running `bluetooth_proxy: active: true`, Home Assistant will automatically route the BLE connection through the closest proxy with the strongest RSSI. The integration's keep-alive and dual-tier timeout mechanisms ensure reliable proxy connectivity.

### Q: How do I add the socket to the Home Assistant Energy Dashboard?
1. Open Home Assistant and navigate to **Settings** > **Dashboards** > **Energy**.
2. Under **Electricity grid** > **Individual devices**, click **Add Device**.
3. Select `sensor.kkl_socket_xxxx_energy` (Cumulative Energy).
4. Save and allow 1–2 hours for the first statistics bars to appear.

---

## 📄 License

This project is licensed under the [MIT License](LICENSE).

## SRCN unit compatibility fix (1.1.1)

A SRCN meter advertising as `YUNM6FF400180426` (MAC
`26:04:18:00:F4:6F`) reports firmware V5 but uses a per-device query
payload `65 6D 65`, rather than the fixed V4/V5 probe presets. Its
verified inner TX XOR key is `0x6D`; the read query on the wire is
`49 48 A5 A6 C0 C8 C0 FA 9A`.

The coordinator uses this verified query for this MAC only, including when a
previous query is cached, and leaves other devices on the existing probe path.
This is a targeted compatibility profile, not general per-device key discovery.
The post-notification-subscription delay is increased to one second.

Validation: five captured readings passed frame reassembly and decoded to the
same measurements as the standalone reader. The patched integration was also
observed polling successfully every 10 seconds in Home Assistant 2026.10.2,
reporting V5 long-frame mode and live voltage/current/power/energy values.
Relay, reset and configuration commands were not validated on this meter.

HACS metadata now includes a repository `hacs.json`, the actual documentation
URL, and the required manifest `issue_tracker`. Automated HACS validation has
not been run.

Standalone protocol regression checks (requires `cryptography`):

```sh
python -m unittest discover -s tests -v
```

### Follow-up: duplicated notification recovery

A later HA session showed every 20-byte and 18-byte BLE notification twice.
The old reassembler combined the first fragment with its duplicate, failed CRC,
discarded the whole buffer, then rejected both trailing fragments. This caused
query timeouts despite successful BLE connections and incoming responses.

The reassembler now preserves the byte stream, searches for the next header
after a CRC failure, and retains a partial header across callbacks. Regression
tests cover repeated first/last fragments over consecutive polls, byte-wise
fragmentation, and recovery after a corrupt frame. Initial successful polling
alone does not establish long-term connection stability.

A replay of the latest 100 notification chunks from the failure recovered 0 valid
replies with the original reassembler and 25 with the patch; all recovered
replies passed both outer CRC and inner checksum validation. The stream recovery
patch still needs installation and sustained validation on the HA host.
