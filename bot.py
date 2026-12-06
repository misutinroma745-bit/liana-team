#!/usr/bin/env python3
"""
Liana Team — бот для публикации постов в официальном Telegram-канале.

Пишешь боту текст (или фото с подписью) -> выбираешь рубрику ->
смотришь предпросмотр -> жмёшь «Опубликовать» -> бот постит в канал
в фирменном оформлении LIANA TEAM.

Без сторонних библиотек: только стандартная библиотека Python.
"""

import html
import json
import os
import sys
import time
import urllib.parse
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
CONFIG_PATH = os.path.join(HERE, "config.json")
REF_PATH = os.path.join(HERE, "referrals.json")

CATEGORIES = {
    "news":     {"label": "Новость",     "emoji": "📢", "tag": "#Лиана"},
    "update":   {"label": "Обновление",  "emoji": "🛠️", "tag": "#Обновление"},
    "release":  {"label": "Релиз",       "emoji": "🚀", "tag": "#Релиз"},
    "important": {"label": "Важно",      "emoji": "⚠️", "tag": "#Важно"},
}

# реакции, которые бот ставит на свои посты и на сообщения пользователя
REACTIONS = {
    "fire": "🔥",
    "heart": "❤️",
    "clap": "👏",
    "idea": "💡",
}

# пользователь -> черновик
pending = {}


# ---------- рефералка ----------

def is_allowed(chat_id):
    """Писать боту может только владелец из config.json (allowed_users)."""
    allowed = CONFIG.get("allowed_users") or []
    return not allowed or chat_id in allowed


def load_refs():
    if os.path.exists(REF_PATH):
        with open(REF_PATH, "r", encoding="utf-8") as f:
            return json.load(f)
    return {"links": {}, "by_link": {}, "users": {}}


REFS = load_refs()


def save_refs():
    with open(REF_PATH, "w", encoding="utf-8") as f:
        json.dump(REFS, f, ensure_ascii=False, indent=2)


def ref_link(chat_id, username=""):
    """Личная пригласительная ссылка пользователя (создаётся один раз)."""
    key = str(chat_id)
    if key in REFS["links"]:
        return REFS["links"][key]["link"]
    name = f"ref_{chat_id}_{username or 'user'}"[:40]
    res = api("createChatInviteLink", {
        "chat_id": CONFIG.get("channel"),
        "name": name,
        "creates_join_request": False,
    })
    link = res["result"]["invite_link"]
    REFS["links"][key] = {
        "link": link,
        "user": username or "",
        "joins": 0,
        "rewarded": 0,
        "created": int(time.time()),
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
    """Выдаёт код награды из списка, если он ещё есть."""
    codes = CONFIG.get("reward_codes", [])
    if not codes:
        send_message(chat_id, "🎉 Награда заслужена! Напиши мне — вручу её вручную.")
        return None
    code = codes.pop(0)
    REFS["users"].setdefault(str(chat_id), {"total": 0, "rewarded": 0})["rewarded"] += 1
    save_refs()
    save_config()
    text = CONFIG.get("reward_text", "🎉 Твоя награда: {code}").format(n=count, code=code)
    send_message(chat_id, text)
    return code


def save_config():
    with open(CONFIG_PATH, "w", encoding="utf-8") as f:
        json.dump(CONFIG, f, ensure_ascii=False, indent=2)


def handle_join(update):
    """Учитываем вступление по реферальной ссылке."""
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
    send_message(
        int(key),
        f"🌿 По твоей ссылке зашёл новый подписчик! Всего: <b>{total}</b>. "
        f"До награды: <b>{max(0, threshold - total)}</b>.",
    )
    if threshold > 0 and total >= threshold and total % threshold == 0:
        give_reward(int(key), total)


# ---------- Telegram API ----------

def api(method, params=None, timeout=40):
    token = CONFIG["token"]
    url = f"https://api.telegram.org/bot{token}/{method}"
    data = None
    if params is not None:
        data = json.dumps(params).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=data,
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def api_upload(method, params, field, filename, fileobj):
    """Отправка файла в Bot API через multipart/form-data."""
    boundary = "----LianaBotBoundary"
    parts = []
    for key, value in params.items():
        parts.append(
            f"--{boundary}\r\nContent-Disposition: form-data; name=\"{key}\"\r\n\r\n{value}\r\n".encode()
        )
    data = fileobj.read()
    mime = "image/png" if filename.lower().endswith(".png") else "image/jpeg"
    parts.append(
        f"--{boundary}\r\nContent-Disposition: form-data; name=\"{field}\"; "
        f"filename=\"{filename}\"\r\nContent-Type: {mime}\r\n\r\n".encode()
        + data + b"\r\n"
    )
    parts.append(f"--{boundary}--\r\n".encode())
    body = b"".join(parts)
    req = urllib.request.Request(
        f"https://api.telegram.org/bot{CONFIG['token']}/{method}",
        data=body,
        headers={"Content-Type": f"multipart/form-data; boundary={boundary}"},
    )
    with urllib.request.urlopen(req, timeout=40) as resp:
        return json.loads(resp.read().decode("utf-8"))


def send_message(chat_id, text, markup=None):
    params = {
        "chat_id": chat_id,
        "text": text,
        "parse_mode": "HTML",
        "disable_web_page_preview": True,
    }
    if markup:
        params["reply_markup"] = markup
    return api("sendMessage", params)


def edit_text(chat_id, message_id, text, markup=None):
    params = {
        "chat_id": chat_id,
        "message_id": message_id,
        "text": text,
        "parse_mode": "HTML",
        "disable_web_page_preview": True,
    }
    if markup:
        params["reply_markup"] = markup
    return api("editMessageText", params)


def set_reaction(chat_id, message_id, emoji, fallback=None):
    """Ставит эмодзи-реакцию на сообщение. Ошибки не роняют бота."""
    variants = [emoji] + ([fallback] if fallback else [])
    for item in variants:
        try:
            api("setMessageReaction", {
                "chat_id": chat_id,
                "message_id": message_id,
                "reaction": [{"type": "emoji", "emoji": item}],
            })
            return True
        except Exception:
            continue
    return False


def answer_callback(cb_id, notice=None):
    params = {"callback_query_id": cb_id}
    if notice:
        params["text"] = notice
    api("answerCallbackQuery", params)


# ---------- оформление ----------

def make_post(text, category, config=None):
    """Возвращает готовый текст поста в фирменном стиле LIANA TEAM."""
    config = config or CONFIG
    cat = CATEGORIES.get(category, CATEGORIES["news"])
    lines = [l.rstrip() for l in text.strip().splitlines() if l.strip() != ""]
    if not lines:
        lines = ["—"]

    # первая короткая строка = заголовок
    if len(lines) > 1 and len(lines[0]) <= 90:
        title = lines[0]
        body_lines = lines[1:]
    else:
        title = cat["label"]
        body_lines = lines

    body = []
    for line in body_lines:
        if line.startswith("- "):
            line = "• " + line[2:]
        body.append(html.escape(line))
    body_text = "\n".join(body) or "—"

    tag = cat["tag"]
    footer = html.escape(config.get("footer", "Команда Лианы"))
    site = config.get("site", "").strip().rstrip("/")

    parts = [
        "🌿 <b>LIANA TEAM</b>",
        "",
        f'{cat["emoji"]} <b>{html.escape(title)}</b>',
        "",
        body_text,
        "",
        "━━━━━━━━━━━━━━━",
        f'{tag}  #LianaTeam',
    ]
    if site:
        parts.append(f'<a href="{html.escape(site, quote=True)}">{footer}</a>')
    else:
        parts.append(footer)

    return "\n".join(parts)


def preview_markup(category):
    row1 = [
        {"text": ("✅ " if k == category else "") + v["label"], "callback_data": "cat:" + k}
        for k, v in CATEGORIES.items()
    ]
    reaction = draft.get("reaction", "fire")
    row2 = [
        {"text": ("▣ " if k == reaction else "") + v, "callback_data": "rx:" + k}
        for k, v in REACTIONS.items()
    ]
    return {
        "inline_keyboard": [
            row1,
            row2,
            [
                {"text": "✅ Опубликовать", "callback_data": "publish"},
                {"text": "✏️ Изменить", "callback_data": "edit"},
                {"text": "❌ Отмена", "callback_data": "cancel"},
            ],
        ]
    }


def preview_text(draft):
    cat = CATEGORIES.get(draft["category"], CATEGORIES["news"])
    channel = CONFIG.get("channel") or "— не задан —"
    reaction = REACTIONS.get(draft.get("reaction", "fire"), "🔥")
    head = (
        "👀 <b>Предпросмотр поста</b>\n"
        f"Канал: <code>{html.escape(str(channel))}</code> · Рубрика: <b>{html.escape(cat['label'])}</b>\n"
        f"Реакция на пост: {reaction}\n"
        "Проверь текст, потом жми «Опубликовать».\n\n"
        "─────────────────\n\n"
    )
    return head + make_post(draft["text"], draft["category"])


# ---------- логика ----------

def handle_message(msg):
    chat_id = msg["chat"]["id"]
    if not is_allowed(chat_id):
        return  # чужие сообщения игнорируются молча
    text = (msg.get("text") or msg.get("caption") or "").strip()
    photo = msg.get("photo")
    file_id = photo[-1]["file_id"] if photo else None

    if text.startswith("/"):
        parts = text.split()
        command = parts[0].split("@")[0].lower()
        username = msg["chat"].get("username", "")
        threshold = CONFIG.get("reward_threshold", 3)

        if command in ("/start", "/help"):
            send_message(
                chat_id,
                "🌿 <b>Liana Team — POST-бот</b>\n\n"
                "Просто пришли мне текст поста. Первая строка станет заголовком, "
                "остальные — телом. Можно прикрепить фото с подписью.\n\n"
                "Дальше выбери рубрику и нажми «Опубликовать» — я оформлю пост "
                "в стиле LIANA TEAM и выложу в официальный канал.\n\n"
                "<b>Рефералка:</b> /ref — своя ссылка, /stats — прогресс, /top — топ.\n"
                "Остальное: /channel — канал, /cancel — сбросить черновик.",
            )
            return
        if command == "/channel":
            send_message(chat_id, f"Канал публикации: <code>{html.escape(str(CONFIG.get('channel')))}</code>")
            return
        if command == "/cancel":
            pending.pop(chat_id, None)
            send_message(chat_id, "Черновик удалён.")
            return
        if command in ("/ref", "/invite", "/referral", "/реф"):
            link = ref_link(chat_id, username)
            _, total, rewarded = ref_stats(chat_id)
            send_message(
                chat_id,
                "🔗 <b>Твоя реферальная ссылка</b>\n"
                f"<code>{html.escape(link)}</code>\n\n"
                f"Приведи <b>{threshold}</b> подписчиков — получишь подарок.\n"
                f"Сейчас: <b>{total}</b> · наград получено: <b>{rewarded}</b>.\n\n"
                "Отправь ссылку другу. Как он вступит в канал, я напишу тебе и обновлю счёт.",
            )
            return
        if command in ("/stats", "/стат"):
            _, total, rewarded = ref_stats(chat_id)
            left = max(0, threshold - (total % threshold or threshold)) if total else threshold
            send_message(
                chat_id,
                f"📊 <b>Твоя статистика</b>\nПриведено: <b>{total}</b>\n"
                f"Наград: <b>{rewarded}</b>\nДо следующей награды: <b>{left}</b>",
            )
            return
        if command == "/top":
            rows = sorted(
                REFS["users"].items(), key=lambda kv: kv[1].get("total", 0), reverse=True
            )[:10]
            if not rows:
                send_message(chat_id, "Пока никто не привёл подписчиков.")
            else:
                text_top = "\n".join(
                    f"{i}. {REFS['links'].get(k, {}).get('user') or k} — {v.get('total', 0)}"
                    for i, (k, v) in enumerate(rows, 1)
                )
                send_message(chat_id, "🏆 <b>Топ рефералов</b>\n" + html.escape(text_top))
            return
        if command == "/setadmin":
            admins = CONFIG.setdefault("admins", [])
            if not admins:
                admins.append(chat_id)
                save_config()
                send_message(chat_id, "✅ Ты назначен администратором бота.")
            elif chat_id in admins:
                send_message(chat_id, "Ты уже администратор.")
            else:
                send_message(chat_id, "Недоступно.")
            return
        if command == "/give" and chat_id in CONFIG.get("admins", []):
            if len(parts) < 2 or not parts[1].isdigit():
                send_message(chat_id, "Формат: /give ID_пользователя")
                return
            target = int(parts[1])
            give_reward(target, ref_stats(target)[1])
            send_message(chat_id, f"Награда выдана пользователю {target}.")
            return
        if command == "/reflinks" and chat_id in CONFIG.get("admins", []):
            lines = [
                f"{v.get('user') or k}: {v['joins']} переходов — <code>{v['link']}</code>"
                for k, v in REFS["links"].items()
            ]
            send_message(chat_id, "🔗 <b>Все ссылки</b>\n" + ("\n".join(lines) or "—"))
            return

    draft = pending.get(chat_id)
    if draft and draft.get("awaiting") == "edit":
        draft["text"] = text
        draft["photo"] = file_id
        draft["awaiting"] = False
    elif not text and not file_id:
        send_message(chat_id, "Пришли текст поста или фото с подписью.")
        return
    else:
        draft = {
            "text": text or "—",
            "category": CONFIG.get("default_category", "news"),
            "reaction": "fire",
            "photo": file_id,
            "awaiting": False,
        }
        pending[chat_id] = draft

    send_message(chat_id, preview_text(draft), preview_markup(draft["category"]))
    # ставим реакцию на присланное сообщение, чтобы было видно, что бот его принял
    set_reaction(chat_id, msg["message_id"], "👀", "👍")


def handle_callback(cb):
    cb_id = cb["id"]
    msg = cb["message"]
    chat_id = msg["chat"]["id"]
    message_id = msg["message_id"]
    data = cb.get("data", "")
    if not is_allowed(chat_id):
        answer_callback(cb_id, "Нет доступа")
        return

    draft = pending.get(chat_id)
    if not draft:
        answer_callback(cb_id, "Черновик уже не активен — пришли новый текст")
        return

    if data.startswith("cat:"):
        draft["category"] = data.split(":", 1)[1]
        answer_callback(cb_id)
        try:
            edit_text(chat_id, message_id, preview_text(draft), preview_markup(draft["category"]))
        except Exception:
            pass
        return

    if data.startswith("rx:"):
        draft["reaction"] = data.split(":", 1)[1]
        answer_callback(cb_id)
        try:
            edit_text(chat_id, message_id, preview_text(draft), preview_markup(draft["category"]))
        except Exception:
            pass
        return

    if data == "edit":
        draft["awaiting"] = True
        answer_callback(cb_id)
        send_message(chat_id, "Пришли новый текст поста — заменю черновик.")
        return

    if data == "cancel":
        pending.pop(chat_id, None)
        answer_callback(cb_id, "Отменено")
        try:
            edit_text(chat_id, message_id, "❌ Черновик отменён.")
        except Exception:
            pass
        return

    if data == "publish":
        channel = CONFIG.get("channel", "")
        if not channel:
            answer_callback(cb_id, "В config.json не указан channel")
            return
        post = make_post(draft["text"], draft["category"])
        if len(post) > 4000:
            answer_callback(cb_id, "Пост слишком длинный (лимит Telegram 4096 символов)")
            return
        try:
            if draft.get("photo"):
                res = api("sendPhoto", {
                    "chat_id": channel,
                    "photo": draft["photo"],
                    "caption": post,
                    "parse_mode": "HTML",
                })
            else:
                res = api("sendMessage", {
                    "chat_id": channel,
                    "text": post,
                    "parse_mode": "HTML",
                    "disable_web_page_preview": True,
                })
        except Exception as exc:
            answer_callback(cb_id, "Ошибка публикации — проверь права бота в канале")
            send_message(chat_id, f"❌ Не получилось опубликовать:\n<code>{html.escape(str(exc))}</code>")
            return

        msg_id = res.get("result", {}).get("message_id")
        if msg_id:
            set_reaction(channel, msg_id, REACTIONS.get(draft.get("reaction", "fire"), "🔥"), "👍")
        pending.pop(chat_id, None)
        answer_callback(cb_id, "Опубликовано ✅")
        username = str(channel).lstrip("@") if str(channel).startswith("@") else None
        link = f"https://t.me/{username}/{msg_id}" if username and msg_id else "—"
        try:
            edit_text(chat_id, message_id, f"✅ <b>Опубликовано в канале</b>\n{link}")
        except Exception:
            send_message(chat_id, f"✅ Опубликовано: {link}")
        return


def load_config():
    global CONFIG
    with open(CONFIG_PATH, "r", encoding="utf-8") as f:
        CONFIG = json.load(f)


def main():
    load_config()
    if not CONFIG.get("token"):
        print("❌ Открой config.json и вставь токен бота от @BotFather", file=sys.stderr)
        sys.exit(1)
    me = api("getMe")
    print(f"Бот: @{me['result'].get('username')} · канал: {CONFIG.get('channel')}")
    print("Жду сообщения... (Ctrl+C — остановить)")

    offset = None
    while True:
        try:
            params = {"timeout": 30, "allowed_updates": ["message", "callback_query", "chat_member"]}
            if offset is not None:
                params["offset"] = offset
            updates = api("getUpdates", params, timeout=40).get("result", [])
            for upd in updates:
                offset = upd["update_id"] + 1
                try:
                    if "message" in upd:
                        handle_message(upd["message"])
                    elif "callback_query" in upd:
                        handle_callback(upd["callback_query"])
                    elif "chat_member" in upd:
                        handle_join(upd)
                except Exception as exc:
                    print(f"Ошибка обработки update: {exc}", file=sys.stderr)
        except KeyboardInterrupt:
            print("\nСтоп.")
            break
        except Exception as exc:
            print(f"Сеть/API: {exc}. Повтор через 5 с...", file=sys.stderr)
            time.sleep(5)


if __name__ == "__main__":
    main()
