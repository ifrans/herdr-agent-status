# Herdr Agent Status

[English](README.md) · [參與開發](CONTRIBUTING.md) · [MIT 授權](LICENSE)

在 [Herdr TUI](https://herdr.dev) 的 Agents 側欄，讓每個任務用一個符號顯示進度。工作時播放動畫，等待輸入時顯示問號，完成後亮起綠色對勾。

![四種任務狀態與十二種工作動畫](docs/preview.gif)

示意圖由插件的動畫引擎產生。字形與間距取決於終端。

| 符號 | 狀態 |
| --- | --- |
| ✻ | 工作中。預設為彩虹漸變呼吸星號，可為不同 Agent 選擇不同動畫。 |
| ? | 等待輸入。琥珀色問號每三秒呼吸一次。 |
| ✓ | 當前會話完成後顯示 5 秒，前 1.5 秒由亮綠漸變為柔和綠。背景會話保留對勾直到你切回查看。 |
| ○ | 空閒。完成提示結束或切回已完成的背景會話後顯示。 |
| · | 未知狀態。 |

## 下載與預覽

在終端執行下列指令。預覽不寫入設定，無需啟動 Herdr。

```sh
git clone https://github.com/ifrans/herdr-agent-status.git
cd herdr-agent-status
sh launch.sh list
sh launch.sh preview star
sh launch.sh preview dots
```

## 安裝本機版本

使用 Herdr TUI 0.9.5、Python 3.11 以上及支援真彩色的終端。執行時只用 Python 標準函式庫，無需額外字型。已在 macOS 和 Ghostty 環境測試，Linux 仍待實機驗證。目前支援預設本機會話。

將專案資料夾放在長期保留的位置。Herdr 會連結至這個目錄。保持 Herdr 伺服器運作，在專案目錄執行下列指令。

```sh
sh launch.sh install
```

如果選中行的星號變白，可以使用亮橙色配色，執行 `sh launch.sh palette claude`。

第一次變更前會備份既有的 Herdr 設定。安裝程式只替換 Agents 列中一個普通的 `"state_icon"`。如果沒有 Agents 區段，會建立預設列。設定經驗證後重新載入，保留其他側欄、主題和快捷鍵。複雜的自訂配置可能需要手動調整。個別 Agent 的專屬列設定仍然優先。

從 Herdr Prism 0.4.0 升級時，先備份個人設定 `prism.json`，在舊專案執行 `sh launch.sh remove`。安裝新版後，將備份內容複製到新插件設定目錄的 `agent-status.json`，再執行 `sh launch.sh configure`。

從 Herdr Pulse 0.2 或 0.3 升級時，請先備份舊的 `pulse.json`，在舊專案中執行 `python3 manage.py remove`，再安裝 Agent Status。自訂動畫可以複製到個人 `agent-status.json` 的 `presets`。

### 透過 Herdr 插件管理器安裝時

首次執行 `herdr plugin action invoke herdr-agent-status.configure` 才會修改側欄。日後編輯個人設定後可用同一指令套用。移除時先執行 `herdr plugin action invoke herdr-agent-status.restore`，等原生側欄恢復後，再執行 `herdr plugin uninstall herdr-agent-status`。請勿同時連結另一份副本。

## 在 Spaces 顯示工作區狀態

安裝後執行 `sh launch.sh spaces on`，即可為每個工作區顯示一個狀態圖示。執行 `sh launch.sh spaces off` 可還原原本的 Spaces 版面，Agents 會繼續運作。預設值為 `"spaces": false`，重新啟動後會保留設定。

工作區採用 Herdr 提供的彙總狀態，沿用全域動畫與配色，並各自計時。個別 Agent 的動畫設定只套用於 Agents。支援預設版面、單一普通的 `"state_icon"` 或 Icons 標準的五個連續欄位，並保留分支與 Git 狀態列。

## 切換與新增動畫

在 Herdr 內執行 `herdr plugin action invoke herdr-agent-status.pick` 開啟即時預覽，也可以在專案目錄執行 `sh launch.sh pick`。用 ↑ ↓ 移動，Enter 套用，Esc 取消。星號標示目前的全域設定。

用 ← → 預覽工作動畫的配色，也可執行 `sh launch.sh palette aurora`。配色可選 `rainbow`、`aurora`、`sunset`、`ocean`、`fire`、`claude`（橙色）、`custom` 或 `preset`（各動畫原色）。在個人設定中使用 `color_cycle_seconds` 調整漸變週期，預設 6 秒。`custom_colors` 可放 2 至 32 個 `#RRGGBB` 色碼。多個動畫同時啟用時會共用顏色規則，可用色階會減少。

`star`, `dots`, `pulse`, `wave`, `moon`, `arc`, `braille`, `diamond`, `sparkle`, `bounce`, `triangle`, `minimal`

```sh
sh launch.sh use random
sh launch.sh use dots
sh launch.sh next
```

在任意目錄都能執行 `herdr plugin action invoke herdr-agent-status.next`。切換會重新載入側欄規則和 Agent Status 背景程序，保留現有終端會話。

在個人 `agent-status.json` 頂層合併以下欄位，保留原本的 `presets` 等設定。儲存後執行 `sh launch.sh configure`。

```json
{
  "active": "random",
  "palette": "rainbow",
  "color_cycle_seconds": 6,
  "custom_colors": ["#70E6FF", "#B895FF", "#FF88B6"],
  "random_pool": ["star", "dots", "pulse"],
  "agents": {"codex": "dots", "claude": "star", "gemini": "sparkle", "opencode": "wave"},
  "completion": {"hold_seconds": 5, "fade_seconds": 1.5, "until_seen": true}
}
```

`agents` 使用小寫名稱，優先於全域選擇，預設為空。上例中未指定的 Agent 每輪工作從 `random_pool` 抽一次，等待確認時保留原選擇。重新載入插件會重設抽選和計時。設 `until_seen` 為 `false` 讓背景會話也按時間清除對勾。

執行 `herdr plugin config-dir herdr-agent-status` 找到個人設定目錄。編輯其中的 `agent-status.json`，在 `presets` 物件內新增下列成員，與上一項用逗號隔開。儲存後執行 `sh launch.sh use mint`。

```json
"mint": {
  "mode": "breathe",
  "frames": "·✧✦",
  "seconds": 2.0,
  "colors": ["#276756", "#89F5C5"]
}
```

- `breathe` 按亮度往返播放。只填一個符號即可固定字形。
- `loop` 依序循環播放。兩個顏色填相同的值即可固定亮度。
- 使用 1 至 32 個單格字元，避免表情符號或全形字。週期為 0.2 至 60 秒，顏色使用六位十六進位 RGB。週期過短可能跳幀。
- `fps` 可設為 5 至 30，預設為 24。其餘狀態由 `icons`、`blocked`、`done` 和 `idle` 控制。修改後執行 `sh launch.sh configure` 套用。

## 移除

刪除專案資料夾前，先在目錄中執行以下指令。

```sh
sh launch.sh remove
```

此指令會停止背景程序、復原原生狀態欄並取消連結，保留個人預設和備份。如果手動修改過插件產生的區塊，程式會停止覆寫。請先保留自己的改動，再對照 `config.toml.pre-agent-status-*` 備份合併設定。

## 運作方式與隱私

一個 Python 背景程序透過 Herdr 本機 Unix socket 讀取 Agent 清單與選用的工作區清單，只寫入顯示用的欄位。工作動畫最多共用 128 條顏色規則，每組最多 16 條，以零寬字元選擇明暗。圖標後方的分隔點由 Herdr 控制。沒有動畫時每 400 毫秒檢查一次。若背景程序中斷，狀態欄位會在四秒後過期，可執行 `sh launch.sh configure` 恢復。

插件不讀取終端捲動歷史，也不對外傳送資料。Herdr 傳回的清單可能包含標題和工作目錄。插件使用識別碼、Agent 名稱、焦點、任務狀態、完成次數和顯示欄位。啟動失敗時請查看個人設定目錄內的 `worker.log`，分享前請遮蔽私人路徑。

本專案由社群獨立開發，採用 [MIT 授權](LICENSE)。
