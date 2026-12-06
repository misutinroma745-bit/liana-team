#!/usr/bin/env python3
"""
Liana Team — бот поддержки.

Пользователи пишут сюда вопросы. Бот присылает быстрый ответ по частым темам
и пересылает сообщение владельцу. Владелец жмёт «Ответить» и отвечает —
бот доставляет ответ пользователю.

Сторонних библиотек нет, только стандартная библиотека Python.
"""

import html
import json
import os
import sys
import time
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
CONFIG_PATH = os.path.join(HERE, "config_support.json")

FAQ = {
    "download": {
        "title": "⬇️ Где скачать Лиану",
        "text": "Лиана доступна для Android (APK), Windows и Linux (portable-сборки). "
                "Актуальные файлы выкладываются в этом канале — смотри закреплённые посты.",
    },
    "sync": {
        "title": "🔄 Синхронизация",
        "text": "Синхронизация работает по локальной сети: десктоп поднимает сервер на порту "
                "47832, телефон подключается к нему в той же Wi-Fi сети. Никаких аккаунтов и облака.",
    },
    "notes": {
        "title": "📝 Заметки",
        "text": "Заметки в Markdown, папки, теги, связи [[...]], обратные ссылки и граф. "
                "Всё хранится локально на устройстве.",
    },
    "shop": {
        "title": "🛒 Покупки и валюта",
        "text": "Список покупок с конвертером KZT / RUB / BYN / USD. Курс кэшируется, "
                "поэтому список работает и без интернета.",
    },
    "channel": {
        "title": "📢 Канал",
        "text": "Официальный канал Liana Team — @lianaconect. Там новости, релизы и советы.",
    },
    "site": {
        "title": "🌐 Сайт",
        "text": "Сайт продукции Лианы и логотипы лежат в файловой системе проекта. "
                "Ссылка будет добавлена в описание канала, когда сайт выйдет в сеть.",
    },
}

FAQ_KEYWORDS = {
    "download": ("скачать", "apk", "скачиван", "установ", "загруз", "download"),
    "sync": ("синхрон", "wi-fi", "вайфай", "сервер", "порт", "телефон и комп"),
    "notes": ("заметк", "markdown", "граф", "тег", "ссылк"),
    "shop": ("покупк", "список", "валют", "курс", "kzt", "rub", "byn", "usd"),
    "channel": ("канал", "подпис", "реклам"),
    "site": ("сайт", "логотип", "страниц"),
}

pending_reply = {}   # owner_chat_id -> user_chat_id
tickets = {}         # user_chat_id -> {"count": n, "username": ...}


def api(method, params=None, timeout=40):
    token = CONFIG["token"]
    url = f"https://api.telegram.org/bot{token}/{method}"
    data = json.dumps(params).encode("utf-8") if params is not None else None
    req = urllib.request.Request(url, data=data, headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def send(chat_id, text, markup=None):
    params = {"chat_id": chat_id, "text": text, "parse_mode": "HTML",
              "disable_web_page_preview": True}
    if markup:
        params["reply_markup"] = markup
    return api("sendMessage", params)


def answer(cb_id, notice=None):
    p = {"callback_query_id": cb_id}
    if notice:
        p["text"] = notice
    api("answerCallbackQuery", p)


def faq_markup():
    return {"inline_keyboard": [[
        {"text": v["title"], "callback_data": "faq:" + k}
        for k, v in list(FAQ.items())[:3]
    ], [
        {"text": v["title"], "callback_data": "faq:" + k}
        for k, v in list(FAQ.items())[3:]
    ]]}


def match_faq(text):
    low = text.lower()
    for key, words in FAQ_KEYWORDS.items():
        if any(w in low for w in words):
            return key
    return None


def faq_text(key):
    item = FAQ[key]
    return f"{item['title']}\n\n{item['text']}"


def owner_menu():
    return {"inline_keyboard": [
        [{"text": "📨 Статистика", "callback_data": "admin:stats"},
         {"text": "📋 Последние обращения", "callback_data": "admin:tickets"}],
        [{"text": "❌ Сбросить режим ответа", "callback_data": "admin:cancel_reply"}],
    ]}


def handle_message(msg):
    chat_id = msg["chat"]["id"]
    username = msg["chat"].get("username", "")
    text = (msg.get("text") or msg.get("caption") or "").strip()
    owner = CONFIG.get("owner_id")

    if chat_id == owner:
        if text.startswith("/start") or text.startswith("/menu"):
            send(chat_id, "🛠 <b>Меню поддержки (владелец)</b>\n\n"
                 "Сюда приходят обращения пользователей. Нажми «Ответить» под обращением, "
                 "затем напиши текст — бот отправит его пользователю.", owner_menu())
            return
        if chat_id in pending_reply:
            target = pending_reply.pop(chat_id)
            try:
                send(target, "💬 <b>Ответ поддержки Liana Team:</b>\n\n" + html.escape(text))
                send(chat_id, f"✅ Ответ отправлен пользователю {target}.", owner_menu())
            except Exception as exc:
                send(chat_id, f"❌ Не удалось ответить: {html.escape(str(exc))}", owner_menu())
            return
        if text.startswith("/stats"):
            total = sum(v["count"] for v in tickets.values())
            send(chat_id, f"📨 Обращений: <b>{total}</b> от <b>{len(tickets)}</b> пользователей.", owner_menu())
            return
        # любое другое сообщение владельца - показываем меню
        send(chat_id, "Выбери действие:", owner_menu())
        return

    if text.startswith("/start"):
        send(chat_id, CONFIG["greeting"], faq_markup())
        return

    # обычный пользователь
    t = tickets.setdefault(str(chat_id), {"count": 0, "username": username})
    t["count"] += 1
    t["username"] = username

    key = match_faq(text)
    if key:
        send(chat_id, "💡 <b>Возможно, ответ уже здесь:</b>\n\n" + faq_text(key) +
             "\n\nЕсли это не помогло — напиши ещё, оператор подключится.")

    # пересылаем обращение владельцу
    try:
        api("forwardMessage", {
            "chat_id": owner,
            "from_chat_id": chat_id,
            "message_id": msg["message_id"],
        })
    except Exception as exc:
        print(f"forward error: {exc}", file=sys.stderr)

    label = html.escape(username or str(chat_id))
    send(owner,
         f"📨 <b>Обращение в поддержку</b> · @{label} · id={chat_id}\n"
         f"Обращений от него: {t['count']}",
         {"inline_keyboard": [[
             {"text": "✉️ Ответить", "callback_data": f"reply:{chat_id}"},
             {"text": "📋 FAQ", "callback_data": "faq:list"},
         ]]})


def handle_callback(cb):
    cb_id = cb["id"]
    chat_id = cb["message"]["chat"]["id"]
    data = cb.get("data", "")

    if data.startswith("faq:"):
        key = data.split(":", 1)[1]
        if key == "list":
            answer(cb_id)
            send(chat_id, "Выбери тему:", faq_markup())
        elif key in FAQ:
            answer(cb_id)
            send(chat_id, faq_text(key))
        return

    if data.startswith("reply:") and chat_id == CONFIG.get("owner_id"):
        target = int(data.split(":", 1)[1])
        pending_reply[chat_id] = target
        answer(cb_id, "Напиши ответ — отправлю пользователю")
        send(chat_id, f"✍️ Напиши ответ для пользователя <code>{target}</code>. "
             "Следующее твоё сообщение будет отправлено ему.", owner_menu())
        return

    if data.startswith("admin:") and chat_id == CONFIG.get("owner_id"):
        action = data.split(":", 1)[1]
        if action == "stats":
            total = sum(v["count"] for v in tickets.values())
            answer(cb_id)
            send(chat_id, f"📨 <b>Статистика поддержки</b>\nОбращений: <b>{total}</b>\n"
                 f"Пользователей: <b>{len(tickets)}</b>", owner_menu())
        elif action == "tickets":
            answer(cb_id)
            if not tickets:
                send(chat_id, "Обращений пока нет.", owner_menu())
            else:
                rows = list(tickets.items())[-15:]
                lines = "\n".join(
                    f"• @{html.escape(v.get('username') or k)} (id {k}) — {v.get('count',0)}"
                    for k,v in rows
                )
                send(chat_id, "📋 <b>Последние обращения</b>\n" + lines, owner_menu())
        elif action == "cancel_reply":
            pending_reply.pop(chat_id, None)
            answer(cb_id, "Режим ответа сброшен")
            send(chat_id, "Режим ответа сброшен.", owner_menu())
        else:
            answer(cb_id)
        return

    answer(cb_id)


def main():
    global CONFIG
    with open(CONFIG_PATH, "r", encoding="utf-8") as f:
        CONFIG = json.load(f)
    if not CONFIG.get("token"):
        print("❌ Впиши токен в config_support.json", file=sys.stderr)
        sys.exit(1)
    me = api("getMe")["result"]
    print(f"Support-бот: @{me.get('username')} · owner={CONFIG.get('owner_id')}", flush=True)
    api("setMyCommands", {"commands": [
        {"command": "start", "description": "Поддержка Liana Team"},
        {"command": "stats", "description": "Статистика обращений (владелец)"},
    ]})

    offset = None
    while True:
        try:
            p = {"timeout": 30, "allowed_updates": ["message", "callback_query"]}
            if offset is not None:
                p["offset"] = offset
            for upd in api("getUpdates", p, timeout=40).get("result", []):
                offset = upd["update_id"] + 1
                try:
                    if "message" in upd:
                        handle_message(upd["message"])
                    elif "callback_query" in upd:
                        handle_callback(upd["callback_query"])
                except Exception as exc:
                    print(f"update error: {exc}", file=sys.stderr)
        except KeyboardInterrupt:
            break
        except Exception as exc:
            print(f"API error: {exc}", file=sys.stderr)
            time.sleep(5)


if __name__ == "__main__":
    main()
