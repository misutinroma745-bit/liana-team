#!/usr/bin/env python3
"""
Liana Team — отдельный реферальный бот.

/ref  — личная пригласительная ссылка на канал
/stats — сколько привёл и сколько наград
/top  — таблица лидеров
Вступления по ссылкам считаются через update chat_member.
"""

import html
import json
import os
import sys
import time
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
CONFIG_PATH = os.path.join(HERE, "config_referral.json")
REF_PATH = os.path.join(HERE, "referrals.json")

REFS = {"links": {}, "by_link": {}, "users": {}}
if os.path.exists(REF_PATH):
    with open(REF_PATH, "r", encoding="utf-8") as f:
        REFS = json.load(f)


def api(method, params=None, timeout=40):
    token = CONFIG["token"]
    url = f"https://api.telegram.org/bot{token}/{method}"
    data = json.dumps(params).encode("utf-8") if params is not None else None
    req = urllib.request.Request(url, data=data, headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def send(chat_id, text, markup=None):
    p = {"chat_id": chat_id, "text": text, "parse_mode": "HTML", "disable_web_page_preview": True}
    if markup:
        p["reply_markup"] = markup
    return api("sendMessage", p)


def save_refs():
    with open(REF_PATH, "w", encoding="utf-8") as f:
        json.dump(REFS, f, ensure_ascii=False, indent=2)


def save_config():
    with open(CONFIG_PATH, "w", encoding="utf-8") as f:
        json.dump(CONFIG, f, ensure_ascii=False, indent=2)


def is_owner(chat_id):
    return chat_id in CONFIG.get("admins", []) or chat_id == CONFIG.get("owner_id")


def ref_link(chat_id, username=""):
    key = str(chat_id)
    if key in REFS["links"]:
        return REFS["links"][key]["link"]
    name = f"ref_{chat_id}_{username or 'user'}"[:40]
    res = api("createChatInviteLink", {
        "chat_id": CONFIG["channel"],
        "name": name,
        "creates_join_request": False,
    })
    link = res["result"]["invite_link"]
    REFS["links"][key] = {
        "link": link, "user": username or "", "joins": 0,
        "rewarded": 0, "created": int(time.time()),
    }
    REFS["by_link"][link] = key
    REFS["users"].setdefault(key, {"total": 0, "rewarded": 0})
    save_refs()
    return link


def ref_stats(chat_id):
    key = str(chat_id)
    info = REFS["links"].get(key, {})
    user = REFS["users"].get(key, {"total": 0, "rewarded": 0})
    return info.get("joins", 0), user.get("total", 0), user.get("rewarded", 0)


def give_reward(chat_id, count):
    user = REFS["users"].setdefault(str(chat_id), {"total": 0, "rewarded": 0})
    user["rewarded"] += 1
    save_refs()
    codes = CONFIG.get("reward_codes", [])
    code = codes.pop(0) if codes else ""
    if codes is not None:
        save_config()
    text = CONFIG.get("reward_text", "🎉 Твоя награда: {code}").format(n=count, code=code)
    send(chat_id, text)
    # уведомляем владельца
    owner = CONFIG.get("owner_id")
    if owner:
        uname = REFS["links"].get(str(chat_id), {}).get("user") or str(chat_id)
        send(owner, f"🎁 <b>Награда выдана</b>\nПользователь: @{html.escape(str(uname))} (id {chat_id})\n"
             f"Привёл: {count}\nТекст: {html.escape(text[:300])}")
    return code or True


def handle_join(update):
    member = update.get("chat_member")
    if not member:
        return
    new = member.get("new_chat_member", {}).get("status")
    old = member.get("old_chat_member", {}).get("status")
    if new not in ("member", "administrator") or old not in ("left", "outside", "kicked"):
        return
    link = (member.get("invite_link") or {}).get("invite_link")
    key = REFS["by_link"].get(link)
    if not key:
        return
    REFS["links"][key]["joins"] = REFS["links"][key].get("joins", 0) + 1
    user = REFS["users"].setdefault(key, {"total": 0, "rewarded": 0})
    user["total"] += 1
    save_refs()

    threshold = CONFIG.get("reward_threshold", 3)
    total = user["total"]
    send(int(key),
         f"🌿 По твоей ссылке зашёл новый подписчик! Всего: <b>{total}</b>. "
         f"До награды: <b>{max(0, threshold - total)}</b>.")
    if threshold > 0 and total >= threshold and total % threshold == 0:
        give_reward(int(key), total)


def owner_menu():
    return {"inline_keyboard": [
        [{"text": "🏆 Топ", "callback_data": "admin:top"},
         {"text": "📊 Сводка", "callback_data": "admin:summary"}],
        [{"text": "🔗 Все ссылки", "callback_data": "admin:links"},
         {"text": "🎁 Коды наград", "callback_data": "admin:codes"}],
        [{"text": "🔄 Обновить", "callback_data": "admin:summary"}],
    ]}


def admin_summary():
    total_users = len(REFS["users"])
    total_joins = sum(v.get("total", 0) for v in REFS["users"].values())
    total_links = len(REFS["links"])
    codes_left = len(CONFIG.get("reward_codes", []))
    threshold = CONFIG.get("reward_threshold", 3)
    return (
        "📊 <b>Сводка рефералки</b>\n"
        f"Ссылок создано: <b>{total_links}</b>\n"
        f"Участников: <b>{total_users}</b>\n"
        f"Всего вступлений по ссылкам: <b>{total_joins}</b>\n"
        f"Порог награды: <b>{threshold}</b>\n"
        f"Кодов наград осталось: <b>{codes_left}</b>"
    )


def display_name(chat_id):
    key = str(chat_id)
    info = REFS["links"].get(key, {})
    u = info.get("user")
    if u:
        return "@" + u
    return f"id:{key}"


def handle_message(msg):
    chat_id = msg["chat"]["id"]
    parts = (msg.get("text") or "").split()
    command = parts[0].split("@")[0].lower() if parts else ""
    username = msg["chat"].get("username", "") or msg["chat"].get("first_name", "")
    threshold = CONFIG.get("reward_threshold", 3)
    # обновляем ник, если уже есть ссылка
    key = str(chat_id)
    if key in REFS["links"] and username:
        REFS["links"][key]["user"] = username
        save_refs()

    if command in ("/start", "/admin", "/menu"):
        if is_owner(chat_id):
            send(chat_id,
                 "🌿 <b>Liana Team — реферальная программа (владелец)</b>\n\n"
                 + admin_summary() + "\n\nВыбери действие:",
                 owner_menu())
        else:
            send(chat_id,
                 "🌿 <b>Liana Team — реферальная программа</b>\n\n"
                 f"Приведи <b>{threshold}</b> подписчиков в канал и получи подарок.\n\n"
                 "/ref — твоя ссылка · /stats — прогресс · /top — лидеры")
        return
    if command == "/help":
        send(chat_id,
             "<b>Команды:</b>\n/ref — личная ссылка\n/stats — статистика\n/top — топ\n"
             "Для владельца: /setadmin, /give ID, /reflinks")
        return
    if command in ("/ref", "/invite", "/referral"):
        link = ref_link(chat_id, username)
        _, total, rewarded = ref_stats(chat_id)
        send(chat_id,
             "🔗 <b>Твоя реферальная ссылка</b>\n"
             f"<code>{html.escape(link)}</code>\n\n"
             f"Приведи <b>{threshold}</b> подписчиков — получишь подарок.\n"
             f"Сейчас: <b>{total}</b> · наград: <b>{rewarded}</b>.")
        return
    if command == "/stats":
        _, total, rewarded = ref_stats(chat_id)
        left = threshold - (total % threshold or threshold) if total else threshold
        send(chat_id,
             f"📊 <b>Статистика</b>\nПриведено: <b>{total}</b>\nНаград: <b>{rewarded}</b>\n"
             f"До следующей награды: <b>{left}</b>")
        return
    if command == "/top":
        rows = sorted(REFS["users"].items(), key=lambda kv: kv[1].get("total", 0), reverse=True)[:10]
        if not rows:
            send(chat_id, "Пока никто не привёл подписчиков.")
        else:
            lines = []
            for i, (k, v) in enumerate(rows, 1):
                name = REFS['links'].get(k, {}).get('user') or k
                if not str(name).startswith('@') and not str(name).startswith('id:'):
                    name = '@' + str(name) if REFS['links'].get(k, {}).get('user') else f'id:{k}'
                lines.append(f"{i}. {name} — {v.get('total', 0)}")
            send(chat_id, "🏆 <b>Топ рефералов</b>\n" + html.escape("\n".join(lines)))
        return
    if command == "/setadmin" and not CONFIG.get("admins"):
        CONFIG.setdefault("admins", []).append(chat_id)
        save_config()
        send(chat_id, "✅ Ты назначен администратором.")
        return
    if is_owner(chat_id) and command == "/give":
        if len(parts) < 2 or not parts[1].isdigit():
            send(chat_id, "Формат: /give ID")
            return
        target = int(parts[1])
        give_reward(target, ref_stats(target)[1])
        send(chat_id, f"Награда выдана пользователю {target}.")
        return
    if is_owner(chat_id) and command == "/reflinks":
        lines = [f"{v.get('user') or k}: {v['joins']} — <code>{v['link']}</code>"
                 for k, v in REFS["links"].items()]
        send(chat_id, "🔗 <b>Все ссылки</b>\n" + ("\n".join(lines) or "—"))
        return


def handle_callback(cb):
    cb_id = cb["id"]
    chat_id = cb["message"]["chat"]["id"]
    msg_id = cb["message"]["message_id"]
    data = cb.get("data", "")
    if not is_owner(chat_id):
        api("answerCallbackQuery", {"callback_query_id": cb_id, "text": "Нет доступа"})
        return
    action = data.split(":", 1)[1] if ":" in data else data
    if action == "summary":
        text = admin_summary()
    elif action == "top":
        rows = sorted(REFS["users"].items(), key=lambda kv: kv[1].get("total", 0), reverse=True)[:15]
        if not rows:
            text = "Пока никто не привёл подписчиков."
        else:
            lines = []
            for i, (k, v) in enumerate(rows, 1):
                name = REFS['links'].get(k, {}).get('user') or k
                label = ('@' + name) if name and not str(name).startswith('id:') and k != name else (name if str(name).startswith('@') else f'id:{k}')
                lines.append(f"{i}. {label} — {v.get('total', 0)}")
            text = "🏆 <b>Топ рефералов</b>\n" + html.escape("\n".join(lines))
    elif action == "links":
        lines = []
        for k, v in REFS["links"].items():
            name = v.get('user')
            label = ('@' + name) if name else f'id:{k}'
            lines.append(f"• {html.escape(label)}: {v.get('joins',0)} — <code>{html.escape(v['link'])}</code>")
        text = "🔗 <b>Все ссылки</b>\n" + ("\n".join(lines[-20:]) or "—")
    elif action == "codes":
        codes = CONFIG.get("reward_codes", [])
        text = "🎁 <b>Коды наград</b>\n" + ("\n".join(f"• <code>{html.escape(c)}</code>" for c in codes) or "Кодов нет.")
    else:
        text = "Неизвестное действие."
    try:
        api("answerCallbackQuery", {"callback_query_id": cb_id})
    except Exception:
        pass
    try:
        api("editMessageText", {
            "chat_id": chat_id, "message_id": msg_id,
            "text": text + "\n\nВыбери действие:",
            "parse_mode": "HTML",
            "disable_web_page_preview": True,
            "reply_markup": owner_menu(),
        })
    except Exception:
        send(chat_id, text, owner_menu())


def main():
    global CONFIG
    with open(CONFIG_PATH, "r", encoding="utf-8") as f:
        CONFIG = json.load(f)
    if not CONFIG.get("token"):
        print("❌ Впиши токен в config_referral.json", file=sys.stderr)
        sys.exit(1)
    me = api("getMe")["result"]
    print(f"Referral-бот: @{me.get('username')} · канал={CONFIG['channel']}", flush=True)
    api("setMyCommands", {"commands": [
        {"command": "start", "description": "Меню / реферальная программа"},
        {"command": "ref", "description": "Моя ссылка"},
        {"command": "stats", "description": "Моя статистика"},
        {"command": "top", "description": "Топ рефералов"},
        {"command": "admin", "description": "Меню владельца"},
    ]})

    offset = None
    while True:
        try:
            p = {"timeout": 30, "allowed_updates": ["message", "callback_query", "chat_member"]}
            if offset is not None:
                p["offset"] = offset
            for upd in api("getUpdates", p, timeout=40).get("result", []):
                offset = upd["update_id"] + 1
                try:
                    if "message" in upd:
                        handle_message(upd["message"])
                    elif "callback_query" in upd:
                        handle_callback(upd["callback_query"])
                    elif "chat_member" in upd:
                        handle_join(upd)
                except Exception as exc:
                    print(f"update error: {exc}", file=sys.stderr)
        except KeyboardInterrupt:
            break
        except Exception as exc:
            print(f"API error: {exc}", file=sys.stderr)
            time.sleep(5)


if __name__ == "__main__":
    main()
