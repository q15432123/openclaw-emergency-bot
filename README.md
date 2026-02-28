# 🦞 OpenClaw Emergency Control Bot

在 Telegram 選單上直接煞車的緊急控制 Bot。

**完全獨立於 OpenClaw 運行，不經過 Lane Queue，直接透過 Gateway API 操作。**

```
┌─ Telegram ──────────────────────────────────────┐
│                                                  │
│  OpenClaw Bot (工作)     Emergency Bot (控制)     │
│  ┌────────────────┐     ┌─────────────────┐      │
│  │ Agent 瘋狂ping │     │ 選單:            │      │
│  │ Queue: ████████│     │ /kill   → 停止  │      │
│  │ /stop 排隊中...│     │ /status → 狀態  │      │
│  └───────┬────────┘     │ /drain  → 清空  │      │
│          │              │ /restart→ 重啟  │      │
│          │              └────────┬────────┘      │
│          │                       │               │
└──────────┼───────────────────────┼───────────────┘
           ▼                       ▼
    ┌─────────────────────────────────────┐
    │         Gateway :18789              │
    │                                     │
    │  Lane Queue ← /stop 卡在這裡       │
    │                                     │
    │  HTTP API  ← /kill 直接到這裡 ✅   │
    └─────────────────────────────────────┘
```

## 快速開始

### 1. 在 @BotFather 建立新 Bot

打開 Telegram，搜尋 `@BotFather`：

```
你：/newbot
BotFather：名字？
你：OpenClaw Emergency
BotFather：username？
你：openclaw_emergency_bot
BotFather：Done! Token: 7123456789:AAxxxxxxxxxxxxxxxxxxxxxxx
```

⚠️ **這必須是一個全新的 bot，不能用 OpenClaw 的 bot token！**

### 2. 取得你的 Telegram User ID

搜尋 `@userinfobot`，發任意訊息，它會回你的 ID（數字）。

### 3. 取得 Gateway Auth Token

查看你的 OpenClaw 設定：
```bash
cat ~/.openclaw/openclaw.json | grep -i "auth\|token"
```

### 4. 修改設定

編輯 `emergency_bot.py` 最上面的 CONFIG 區塊：

```python
TELEGRAM_BOT_TOKEN = "7123456789:AAxxxxxxxxxxxxxxxxxxxxxxx"  # 步驟 1 的 token
GATEWAY_HOST = "http://127.0.0.1:18789"                      # 你的 Gateway 地址
GATEWAY_TOKEN = "your-gateway-auth-token"                     # 步驟 3 的 token
ALLOWED_USER_IDS = [你的數字ID]                                # 步驟 2 的 ID
```

### 5. 安裝 & 啟動

#### 方式 A：直接運行
```bash
cd openclaw-emergency-bot
pip install -r requirements.txt
python3 emergency_bot.py
```

#### 方式 B：Docker
```bash
cd openclaw-emergency-bot
docker compose up -d
```

#### 方式 C：systemd 常駐（推薦）
```bash
# 複製檔案
sudo cp -r openclaw-emergency-bot /opt/
sudo cp openclaw-emergency.service /etc/systemd/system/

# 修改 service 裡的 YOUR_USERNAME
sudo nano /etc/systemd/system/openclaw-emergency.service

# 安裝依賴
cd /opt/openclaw-emergency-bot
pip install -r requirements.txt

# 啟動
sudo systemctl daemon-reload
sudo systemctl enable openclaw-emergency
sudo systemctl start openclaw-emergency

# 查看狀態
sudo systemctl status openclaw-emergency
```

### 6. 測試

打開 Telegram，找到你的 Emergency Bot：

1. 點選單按鈕（左下角「選單」）
2. 你會看到所有指令列表
3. 點 `/status` 測試連線

## 指令列表

| 指令 | 功能 | 使用場景 |
|------|------|---------|
| `/kill` | 🔴 停止所有任務 | Agent 失控瘋狂 ping |
| `/status` | 📊 系統狀態 | 檢查 queue 深度 |
| `/drain` | 🟡 清空佇列 | Queue 堆積太多 |
| `/restart` | 🔄 重啟 Gateway | Gateway 卡死 |
| `/pause` | ⏸ 暫停接受任務 | 想暫時停用 |
| `/resume` | ▶️ 恢復接受任務 | 解除暫停 |
| `/cost` | 💰 查看花費 | 監控 API 帳單 |
| `/help` | ❓ 指令說明 | — |

## 注意事項

- 此 Bot 必須和 OpenClaw Gateway 在同一台機器上（或能存取到 Gateway 的 HTTP API）
- 如果 Gateway 在 Docker 裡，注意 network 設定（用 `host` mode 或設定 docker network）
- `/restart` 指令需要 Bot 有執行 `openclaw gateway stop/start` 的系統權限
- `ALLOWED_USER_IDS` 一定要設，否則任何人都能控制你的 Gateway

## Gateway API 說明

這個 Bot 使用的 API endpoints（依 OpenClaw 版本可能不同）：

```
GET  /api/status              → 系統狀態
GET  /api/sessions            → 列出 sessions
POST /api/sessions/:id/abort  → 中斷特定 session
POST /api/sessions/:id/drain  → 清空特定 session queue
POST /api/pause               → 暫停
POST /api/resume              → 恢復
```

如果某些 API 不存在，Bot 會回報失敗。你可以用 `/restart` 作為後備方案（直接重啟整個 Gateway 進程）。
