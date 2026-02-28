#!/usr/bin/env python3
"""
OpenClaw Emergency Control Bot for Telegram
============================================
獨立於 OpenClaw 運行的緊急控制 Bot。
直接透過 Gateway HTTP API 操作，完全不經過 Lane Queue。

用法：
  1. 在 @BotFather 建立新 bot，拿到 token
  2. 修改下方 CONFIG
  3. python3 emergency_bot.py

TG 選單會自動出現：
  /kill     - 強制停止所有任務
  /status   - 查看系統狀態
  /drain    - 清空等待佇列
  /restart  - 重啟 Gateway
  /pause    - 暫停接受新任務
  /resume   - 恢復接受任務
  /cost     - 查看目前花費
  /help     - 顯示所有指令
"""

import logging
import subprocess
import json
import time
from datetime import datetime

import telebot
from telebot.types import BotCommand
import requests

# ============================================================
# CONFIG — 請修改這裡
# ============================================================
TELEGRAM_BOT_TOKEN = "YOUR_EMERGENCY_BOT_TOKEN"   # 從 @BotFather 取得（不是 OpenClaw 的 bot）
GATEWAY_HOST = "http://127.0.0.1:18789"            # OpenClaw Gateway 地址
GATEWAY_TOKEN = "YOUR_GATEWAY_AUTH_TOKEN"           # Gateway 的 auth token
ALLOWED_USER_IDS = [123456789]                      # 只有你的 TG user ID 能用

# 進階設定
QUEUE_ALERT_THRESHOLD = 30   # Queue 超過這個數就自動警告
COST_ALERT_THRESHOLD = 5.0   # 每小時花費超過這個就警告（USD）
AUTO_KILL_THRESHOLD = 100    # Queue 超過這個數就自動 kill
# ============================================================

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s"
)
log = logging.getLogger("emergency-bot")

bot = telebot.TeleBot(TELEGRAM_BOT_TOKEN)


# ── helpers ──────────────────────────────────────────────────

def is_authorized(message) -> bool:
    """只允許白名單用戶操作"""
    if message.from_user.id not in ALLOWED_USER_IDS:
        bot.reply_to(message, "⛔ 你沒有權限使用這個控制台。")
        return False
    return True


def gateway_request(method: str, path: str, **kwargs) -> requests.Response | None:
    """送 request 到 Gateway API"""
    url = f"{GATEWAY_HOST}{path}"
    headers = {"Authorization": f"Bearer {GATEWAY_TOKEN}"}
    try:
        resp = requests.request(method, url, headers=headers, timeout=10, **kwargs)
        return resp
    except requests.exceptions.ConnectionError:
        return None
    except requests.exceptions.Timeout:
        return None


def get_sessions() -> list[dict]:
    """取得所有活躍 session"""
    resp = gateway_request("GET", "/api/sessions")
    if resp and resp.ok:
        return resp.json() if isinstance(resp.json(), list) else resp.json().get("sessions", [])
    return []


def abort_session(session_id: str) -> bool:
    """中斷特定 session"""
    resp = gateway_request("POST", f"/api/sessions/{session_id}/abort")
    return resp is not None and resp.ok


# ── commands ─────────────────────────────────────────────────

@bot.message_handler(commands=["start", "help"])
def cmd_help(message):
    if not is_authorized(message):
        return

    help_text = """
🦞 <b>OpenClaw 緊急控制台</b>

<b>緊急操作：</b>
🔴 /kill — 強制停止所有 Agent 任務
🟡 /drain — 清空等待中的佇列
🔄 /restart — 重啟整個 Gateway

<b>監控：</b>
📊 /status — 系統狀態 + Queue 深度
💰 /cost — 目前 API 花費

<b>流量控制：</b>
⏸ /pause — 暫停接受新任務
▶️ /resume — 恢復接受任務

<i>所有操作直接透過 Gateway API，不經過 Queue</i>
"""
    bot.reply_to(message, help_text, parse_mode="HTML")


@bot.message_handler(commands=["kill"])
def cmd_kill(message):
    """🔴 強制停止所有 agent 任務"""
    if not is_authorized(message):
        return

    bot.reply_to(message, "🔴 正在停止所有任務...")

    sessions = get_sessions()
    if not sessions:
        bot.send_message(message.chat.id, "ℹ️ 沒有活躍的 session，或 Gateway 無法連線。")
        return

    killed = 0
    failed = 0
    for s in sessions:
        sid = s.get("id") or s.get("sessionId", "")
        if sid and abort_session(sid):
            killed += 1
        else:
            failed += 1

    report = f"✅ 已停止 <b>{killed}</b> 個 session"
    if failed:
        report += f"\n⚠️ {failed} 個 session 停止失敗"

    bot.send_message(message.chat.id, report, parse_mode="HTML")


@bot.message_handler(commands=["status"])
def cmd_status(message):
    """📊 查看系統狀態"""
    if not is_authorized(message):
        return

    # 檢查 Gateway 是否存活
    resp = gateway_request("GET", "/api/status")
    if resp is None:
        bot.reply_to(message, "❌ <b>Gateway 無回應！</b>\n可能已經掛了，試試 /restart", parse_mode="HTML")
        return

    if not resp.ok:
        bot.reply_to(message, f"⚠️ Gateway 回應異常：{resp.status_code}")
        return

    try:
        data = resp.json()
    except Exception:
        bot.reply_to(message, "⚠️ 無法解析 Gateway 回應")
        return

    # 組裝狀態報告
    sessions = data.get("sessions", [])
    if isinstance(data, list):
        sessions = data

    report = "📊 <b>OpenClaw 系統狀態</b>\n\n"
    report += f"🟢 Gateway: <b>運行中</b>\n"
    report += f"📅 {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n\n"

    if sessions:
        report += "<b>活躍 Sessions：</b>\n"
        total_queue = 0
        for s in sessions:
            agent = s.get("agentId", "unknown")
            queue = s.get("queueDepth", 0)
            status = s.get("status", "unknown")
            total_queue += queue

            # 狀態 emoji
            if queue > QUEUE_ALERT_THRESHOLD:
                emoji = "🔴"
            elif queue > 10:
                emoji = "🟡"
            else:
                emoji = "🟢"

            report += f"  {emoji} <b>{agent}</b>: queue={queue}, status={status}\n"

        report += f"\n📦 總 Queue 深度: <b>{total_queue}</b>"

        if total_queue > AUTO_KILL_THRESHOLD:
            report += "\n\n🚨 <b>警告：Queue 過深！建議立即 /kill</b>"
        elif total_queue > QUEUE_ALERT_THRESHOLD:
            report += "\n\n⚠️ Queue 偏高，注意監控"
    else:
        report += "ℹ️ 目前沒有活躍 session"

    bot.reply_to(message, report, parse_mode="HTML")


@bot.message_handler(commands=["drain"])
def cmd_drain(message):
    """🟡 清空所有 session 的等待佇列"""
    if not is_authorized(message):
        return

    bot.reply_to(message, "🟡 正在清空佇列...")

    sessions = get_sessions()
    drained = 0
    for s in sessions:
        sid = s.get("id") or s.get("sessionId", "")
        if sid:
            resp = gateway_request("POST", f"/api/sessions/{sid}/drain")
            if resp and resp.ok:
                drained += 1

    bot.send_message(
        message.chat.id,
        f"✅ 已清空 <b>{drained}</b> 個 session 的佇列",
        parse_mode="HTML"
    )


@bot.message_handler(commands=["restart"])
def cmd_restart(message):
    """🔄 重啟 Gateway"""
    if not is_authorized(message):
        return

    bot.reply_to(message, "🔄 正在重啟 Gateway...\n⏳ 大約需要 10-15 秒")

    try:
        # 先優雅停止
        subprocess.run(
            ["openclaw", "gateway", "stop"],
            timeout=15,
            capture_output=True
        )
        time.sleep(3)

        # 重新啟動
        subprocess.Popen(
            ["openclaw", "gateway", "start"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL
        )
        time.sleep(5)

        # 檢查是否成功
        resp = gateway_request("GET", "/api/status")
        if resp and resp.ok:
            bot.send_message(message.chat.id, "✅ Gateway 重啟成功！")
        else:
            bot.send_message(message.chat.id, "⚠️ Gateway 重啟中，可能需要多等幾秒...")

    except subprocess.TimeoutExpired:
        # 優雅停止超時，強制 kill
        subprocess.run(["pkill", "-9", "-f", "openclaw"], capture_output=True)
        time.sleep(2)
        subprocess.Popen(
            ["openclaw", "gateway", "start"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL
        )
        bot.send_message(message.chat.id, "⚠️ 強制重啟完成。請等 10 秒後用 /status 確認。")

    except Exception as e:
        bot.send_message(message.chat.id, f"❌ 重啟失敗：{e}")


@bot.message_handler(commands=["pause"])
def cmd_pause(message):
    """⏸ 暫停接受新任務"""
    if not is_authorized(message):
        return

    resp = gateway_request("POST", "/api/pause")
    if resp and resp.ok:
        bot.reply_to(message, "⏸ 已暫停接受新任務。\n用 /resume 恢復。")
    else:
        bot.reply_to(message, "⚠️ Gateway 可能不支援 pause API，嘗試用 /kill 代替。")


@bot.message_handler(commands=["resume"])
def cmd_resume(message):
    """▶️ 恢復接受任務"""
    if not is_authorized(message):
        return

    resp = gateway_request("POST", "/api/resume")
    if resp and resp.ok:
        bot.reply_to(message, "▶️ 已恢復接受新任務。")
    else:
        bot.reply_to(message, "⚠️ Gateway 可能不支援 resume API。")


@bot.message_handler(commands=["cost"])
def cmd_cost(message):
    """💰 查看花費"""
    if not is_authorized(message):
        return

    resp = gateway_request("GET", "/api/status")
    if resp is None or not resp.ok:
        bot.reply_to(message, "❌ 無法取得花費資訊")
        return

    try:
        data = resp.json()
        # OpenClaw 的 status API 可能包含 cost 資訊
        # 具體欄位依版本而異
        cost = data.get("cost", {})
        total = cost.get("total", "N/A")
        today = cost.get("today", "N/A")

        report = "💰 <b>API 花費</b>\n\n"
        report += f"  今日: <b>${today}</b>\n"
        report += f"  累計: <b>${total}</b>\n"

        if isinstance(today, (int, float)) and today > COST_ALERT_THRESHOLD:
            report += f"\n🚨 <b>今日花費已超過 ${COST_ALERT_THRESHOLD} 警戒線！</b>"

        bot.reply_to(message, report, parse_mode="HTML")
    except Exception:
        bot.reply_to(message, "ℹ️ 花費資訊格式無法辨識，請直接檢查 API provider dashboard。")


# ── register menu ────────────────────────────────────────────

def setup_bot_menu():
    """在 Telegram 選單註冊所有指令"""
    commands = [
        BotCommand("kill",    "🔴 強制停止所有任務"),
        BotCommand("status",  "📊 查看系統狀態"),
        BotCommand("drain",   "🟡 清空等待佇列"),
        BotCommand("restart", "🔄 重啟 Gateway"),
        BotCommand("pause",   "⏸ 暫停接受任務"),
        BotCommand("resume",  "▶️ 恢復接受任務"),
        BotCommand("cost",    "💰 查看 API 花費"),
        BotCommand("help",    "❓ 顯示所有指令"),
    ]
    bot.set_my_commands(commands)
    log.info("✅ Bot menu commands registered")


# ── main ─────────────────────────────────────────────────────

if __name__ == "__main__":
    setup_bot_menu()
    log.info("🦞 OpenClaw Emergency Bot 已啟動")
    log.info(f"   Gateway: {GATEWAY_HOST}")
    log.info(f"   Allowed users: {ALLOWED_USER_IDS}")

    # 啟動 polling
    bot.infinity_polling(timeout=30, long_polling_timeout=30)
