# KKL BLE - Home Assistant 藍牙測電插座整合

[![hacs_badge](https://img.shields.io/badge/HACS-Custom-41BDF5.svg)](https://github.com/hacs/integration)
[![HA Version](https://img.shields.io/badge/Home%20Assistant-2024.4%2B-blue.svg)](https://www.home-assistant.io/)
[![IoT Class](https://img.shields.io/badge/IoT%20Class-Local%20Polling-brightgreen.svg)](https://www.home-assistant.io/blog/2016/02/12/classifying-the-internet-of-things/#classifiers)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

[繁體中文](README_zh.md) | [English](README.md)

專為 **控控樂 (KKL / Yunmu)** 藍牙智慧測電計量插座（**YM-S1-BE**、**YM-S1-BES** 系列）打造的 Home Assistant 自訂整合。

**100% 純本地藍牙離線通訊**，完全不依賴任何外部雲端伺服器與微信小程式 Token，支援秒級即時遙測，並具備針對 ESPHome Bluetooth Proxy 的高抗干擾與斷線自癒機制。

---

## 🌟 核心特色

* **100% 純本地離線運作 (Zero-Cloud)**：
  * 直接透過本地藍牙（BLE）與插座通訊，開關控制與電量測量完全不經雲端。
  * 無需抓取微信小程式 Token、不依賴外網，即使家中斷網也能穩定運作。
* **全自動自適應協商引擎 (Universal Adaptive Protocol Engine)**：
  * 自動探測、識別並鎖定設備的底層原生通訊協定，支援市面全系列控控樂插座：
    * **Mode 1 V5 遮罩長幀**：幀頭 `0xEC, 0xED`、物理 MAC 導出 XOR 掩碼與 CRC16 校驗種子（`YM-S1-BES V5`）。
    * **Mode 1 V4 遮罩長幀**：`YM-S1-BES V4` 插座。
    * **Raw V5 明文短幀**：幀頭 `0xCA, 0xC4`、18 位元組明文格式（`YM-S1-BE V5`）。
  * **工作幀記憶持久化 (Working Frame Persistence)**：成功協商後自動將工作幀快取至設定中，Home Assistant 重啟或重新載入時**無需重新探測，約 100ms 瞬間連通**。
* **高抗干擾與 Bluetooth Proxy 韌性強化**：
  * **雙層超時機制**：已鎖定幀提供 3.5 秒超時（寬容 Wi-Fi 網路抖動與 BLE ARQ 重傳），探測幀提供 2 次重試 1.5 秒超時（免疫單次 RF 射頻掉包）。
  * **連線保持（Keep-Alive）架構**：輪詢期間保持 BLE 連線，避免頻繁斷連重連導致 ESPHome Proxy 出現 GATT Error `-2`。
  * **暫態掉包容錯**：動態容錯門檻，偶發 1~2 次藍牙掉包不閃爍「不可用（Unavailable）」。
* **完整即時遙測與 Home Assistant 能源儀表板**：
  * 即時數值：電壓 (V)、電流 (A)、即時功率 (W)、功率因數 (Power Factor)。
  * 累計統計：累計電量 (kWh)、累計金額、通電時長 (分鐘)、碳排放量 (kg)、藍牙訊號強度 (RSSI)。
  * 累計電量具備 `total_increasing` 狀態分類，可直接無縫接入 Home Assistant 官方**能源儀表板 (Energy Dashboard)**。
* **專屬診斷感測器：解碼模式 (`protocol_mode`)**：
  * 在 HA 裝置面板的「診斷」區塊中即時呈現當前鎖定的通訊協定（如 `Mode 1 V5 (遮罩長幀)`、`Raw V5 (明文短幀)`）及幀頭、加密演算法、封包長度等詳細屬性。
* **安全保護與硬體控制**：
  * 繼電器開關 (Switch)。
  * 通電開關狀態 (Power-On Status)：可設定斷電復電後為「開啟」、「關閉」或「記憶斷電前狀態」。
  * 告警與過載功率限制 (W) 及每度電費單價設定。
  * 實體按鈕：更新數據、電量清零、時間清零、金額清零、全部清零。
* **極簡現代化配置流程**：
  * 核心設定「數據輪詢間隔」採用 HA 原生數字方塊選擇器 (`NumberSelector`) 置頂。
  * 選填項目（序號、Token、PIN 碼）採用 HA 原生摺疊分區（`Sections`）收納，預設保持收合，介面清爽零負擔。
  * 裝置資訊僅保留原生 `Bluetooth:` 連線標記，點擊直接開啟 HA 藍牙廣播監控。

---

## 🔌 支援硬體規格

| 型號 | 韌體版本 | 通訊模式 | 封包長度 | 加密校驗方式 |
| :--- | :---: | :---: | :---: | :--- |
| **YM-S1-BES** | V5 | Mode 1 V5 | 38 Bytes | XOR 掩碼 + CRC16 |
| **YM-S1-BES** | V4 | Mode 1 V4 | 38 Bytes | XOR 掩碼 + CRC16 |
| **YM-S1-BE** | V5 | Raw V5 | 18 Bytes | 明文 |

> 插座通電後會持續發送藍牙廣播，廣播名稱通常帶有 `YUNM` 前綴。

---

## 📦 安裝指南

### 方法一：透過 HACS 安裝（推薦）

1. 開啟 Home Assistant 的 **HACS**。
2. 點擊右上角的三個點，選擇 **自訂存放庫 (Custom repositories)**。
3. 輸入本專案 GitHub 網址，類別選擇 **整合 (Integration)**。
4. 在 HACS 搜尋 **KKL BLE** 並點擊下載。
5. 重新啟動 Home Assistant。

### 方法二：手動安裝

1. 下載本專案最新原始碼 Release。
2. 將 `custom_components/kkl_ble` 資料夾複製到 Home Assistant 的 `config/custom_components/` 目錄下。
3. 確認目錄結構如下：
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
4. 重新啟動 Home Assistant。

---

## ⚙️ 設定流程

### 1. 藍牙自動發現 (Auto Discovery)

當插座插上電源，且位於 Home Assistant 本機藍牙或 ESPHome Bluetooth Proxy 訊號範圍內：
1. 前往 **設定** > **裝置與服務**。
2. 系統會自動彈出發現新設備 **KKL Socket XXXX**。
3. 點擊 **設定 (Configure)**。
4. 確認設定表單：
   * **數據輪詢間隔（秒）**：預設為 `30` 秒（藍牙環境建議設定為 `10`~`60` 秒）。
   * **選填項目（預設摺疊收合）**：
     * **設備序號 (SN)**：選填（例如 `KK00264IEXXX`）。僅用於在 HA 裝置卡片顯示官方序號；留空則自動以 MAC 識別，**不影響本地測電**。
     * **微信小程式 Token**：選填。純本地藍牙控制**請留空**。
     * **PIN 碼**：測電插座不需填寫，**請留空**。
5. 點擊 **送出** 即完成安裝！

### 2. 手動新增設備

若未自動彈出發現通知：
1. 前往 **設定** > **裝置與服務** > **新增整合**。
2. 搜尋 **KKL BLE**。
3. 從掃描到的藍牙裝置清單中選擇您的設備，或選擇 **手動輸入 MAC 地址**。
4. 輸入 12 碼藍牙 MAC 地址（例如 `26:04:18:00:XX:XX`），確認送出即可。

### 3. 修改選項

隨時可以在 KKL BLE 整合卡片上點擊 **設定**，快速調整輪詢間隔或修改選填資訊。

---

## 📊 實體與感測器清單

### 數值量測與狀態實體

| 實體名稱 | 網域 (Domain) | 分類 | 說明 |
| :--- | :--- | :---: | :--- |
| **插座開關** | `switch` | - | 控制繼電器開閉 (On / Off) |
| **即時電壓** | `sensor` | - | 即時交流電壓 (V) |
| **即時電流** | `sensor` | - | 即時交流電流 (A) |
| **即時功率** | `sensor` | - | 即時有效功率 (W) |
| **功率因數** | `sensor` | - | 功率因數 (0.00 ~ 1.00) |
| **累計電量** | `sensor` | - | 累計消耗度數 (kWh) *(支援官方能源儀表板)* |
| **累計金額** | `sensor` | - | 依設定電價計算的累計電費金額 |
| **累計時長** | `sensor` | 診斷 | 累計通電運作時間（分鐘） |
| **碳排放量** | `sensor` | - | 預估碳排放總量 (kg) |
| **訊號強度 (RSSI)** | `sensor` | 診斷 | 藍牙收訊訊號強度 (dBm) |
| **解碼模式** | `sensor` | 診斷 | 當前鎖定的通訊協定、幀頭與加密詳細屬性 |

### 設定與控制實體

| 實體名稱 | 網域 (Domain) | 分類 | 說明 |
| :--- | :--- | :---: | :--- |
| **通電預設狀態** | `select` | 設定 | 斷電復電後的繼電器動作（`初始關閉`、`初始開啟`、`記憶斷電前狀態`） |
| **電費單價** | `number` | 設定 | 每度電費單價（用於計算累計金額） |
| **告警功率** | `number` | 設定 | 過載功率限制門檻 (W) |
| **點動定時時間** | `number` | 設定 | 開啟後的自動關閉倒數秒數 |
| **更新數據** | `button` | 診斷 (預設停用) | 立即向插座發送查詢請求進行手動更新（預設隱藏停用） |
| **電量清零** | `button` | 診斷 | 將累計電量歸零重計 |
| **時間清零** | `button` | 診斷 | 將累計計時歸零重計 |
| **金額清零** | `button` | 診斷 | 將累計金額歸零重計 |
| **全部清零** | `button` | 診斷 | 將所有統計數據一次全部歸零 |

---

## ❓ 常見問題 (FAQ)

### Q: 參數中的「微信 Token」、「設備序號」、「PIN 碼」有需要填寫嗎？
**完全不需要！全部留空才是最推薦的 100% 純本地離線模式。**
* **微信 Token**：僅用於向雲端 API 查詢設備資訊。留空會直接關閉雲端客戶端，反應更俐落且零外網相依。
* **設備序號 (SN)**：僅用於在 HA 裝置資訊卡片上顯示好看的官方序號。本地藍牙封包加解密與校驗碼完全由硬體 MAC 計算，不依賴序號。
* **PIN 碼**：這是智慧門鎖等特殊設備的欄位，測電插座完全不支援且不需要。

### Q: 如何搭配 ESPHome Bluetooth Proxy 使用？
完全不需要任何特殊設定！只要您的區域網路內有運行 ESPHome Bluetooth Proxy（設定包含 `bluetooth_proxy: active: true`），Home Assistant 的藍牙核心會自動選擇收訊最佳的代理節點建立連線。整合內建的 Keep-Alive 連線保持機制能確保 Bluetooth Proxy 長時間穩定通訊。

### Q: 如何將累計電量加入 Home Assistant 能源儀表板 (Energy Dashboard)？
1. 開啟 Home Assistant，前往 **設定** > **儀表板** > **能源**。
2. 在 **個別裝置 (Individual devices)** 區塊點擊 **新增裝置**。
3. 選擇 `sensor.kkl_socket_xxxx_energy`（累計電量）。
4. 儲存設定，等待約 1~2 小時讓系統生成第一批統計長條圖。

---

## 📄 授權條款 (License)

本專案採用 [MIT License](LICENSE) 開源授權。
