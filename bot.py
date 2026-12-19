import requests
import json
import base64
import os
from bs4 import BeautifulSoup
from datetime import datetime, timedelta, time
from zoneinfo import ZoneInfo
import time as clock

URL = "https://standknife.org/promo"
TZ = ZoneInfo("Europe/Kyiv")

GITHUB_REPO = "trubacovsasa87-max/sk-promo-app"

def upload_promocodes():
    token = os.environ["GITHUB_TOKEN"]    

    with open("promocodes.json", "r") as f:
        content = f.read()

    url = f"https://api.github.com/repos/{GITHUB_REPO}/contents/promocodes.json"

    headers = {
        "Authorization": f"Bearer {token}",
        "Accept": "application/vnd.github+json"
    }

    response = requests.get(url, headers=headers)
    response.raise_for_status()
    sha = response.json()["sha"]

    data = {
        "message": "Update promo codes",
        "content": base64.b64encode(content.encode()).decode(),
        "sha": sha
    }

    result = requests.put(url, headers=headers, json=data)
    result.raise_for_status()

    print("Промокоды опубликованы на GitHub!", flush=True)

TOKEN = os.environ["BOT_TOKEN"]
CHAT_ID = os.environ["CHAT_ID"]
ADMIN_ID = int(CHAT_ID)

def get_codes():
    r = requests.get(URL, timeout=(10, 30))
    r.raise_for_status()
    soup = BeautifulSoup(r.text, "html.parser")
    return {
        x.get_text(strip=True).replace("Копировать", "").strip()
        for x in soup.select(".NlN-Pa_stub")
    }

def send(message):
    r = requests.post(
        f"https://api.telegram.org/bot{TOKEN}/sendMessage",
        data={"chat_id": CHAT_ID, "text": message},
        timeout=30
    )
    r.raise_for_status()
    if not r.json().get("ok"):
        raise RuntimeError("Ошибка Telegram")

offset = 0
SUBSCRIBERS_FILE = "subscribers.json"

def load_subscribers():
    try:
        with open(SUBSCRIBERS_FILE, "r") as f:
            return set(map(int, json.load(f)))
    except FileNotFoundError:
        return set()

def save_subscribers():
    with open(SUBSCRIBERS_FILE, "w") as f:
        json.dump(sorted(subscribers), f)

subscribers = load_subscribers()

def send_to(chat_id, message):
    requests.post(
        f"https://api.telegram.org/bot{TOKEN}/sendMessage",
        data={"chat_id": chat_id, "text": message},
        timeout=30
    ).raise_for_status()   


def is_admin(chat_id):
    return int(chat_id) == ADMIN_ID


def admin_only(chat_id):
    return is_admin(chat_id)


def check_commands():
    global offset, paused

    r = requests.get(
        f"https://api.telegram.org/bot{TOKEN}/getUpdates",
        params={"offset": offset, "timeout": 1},
        timeout=5
    )
    r.raise_for_status()

    for update in r.json().get("result", []):
        offset = update["update_id"] + 1

        msg = update.get("message", {})
        
        chat_id = msg.get("chat", {}).get("id")
        text = msg.get("text", "")
        parts = text.split(maxsplit=1)
        command = parts[0].split("@")[0] if parts else ""
        broadcast_text = parts[1] if len(parts) > 1 else ""
        if not chat_id:
            continue

        admin_commands = ("/admin", "/stats", "/test", "/broadcast", "/pause", "/resume")

        if command in admin_commands and not is_admin(chat_id):
            send_to(chat_id, "Эта команда доступна только администратору.")
            continue

        if command == "/admin":
            answer = "Админ-панель 💜\\n/stats — статистика\\n/test — тестовое сообщение\\n/broadcast — рассылка\\n/pause — пауза\\n/resume — продолжить"

        elif command == "/test":
            answer = "Тестовое сообщение! Бот отправляет сообщения 💜"

        elif command == "/stats":
            answer = "Статистика 💜\\nБот работает.\\nНайденных промокодов: " + str(len(old_codes))
        elif command == "/pause":
            paused = True
            answer = "Автоматические проверки приостановлены. ⏸"

        elif command == "/resume":
            paused = False
            answer = "Автоматические проверки возобновлены. ▶️"
        elif command == "/start":
            subscribers.add(int(chat_id))
            save_subscribers()
            answer = "Ты подписался на уведомления SK Promo Bot 💜"

        elif command == "/help":
            answer = "Команды: /start, /help, /codes, /time, /status, /stop"
        elif command == "/stop":
            subscribers.discard(int(chat_id))
            save_subscribers()
            answer = "Ты отписался от уведомлений. Для подписки снова напиши /start."   
        elif command == "/broadcast":
            if not broadcast_text:
                answer = "Напиши текст: /broadcast Привет всем!"
            else:
                sent = 0
                failed = 0
                for subscriber_id in list(subscribers):
                    try:
                        send_to(subscriber_id, broadcast_text)
                        sent += 1
                    except Exception:
                        failed += 1
                answer = f"Рассылка завершена 💜 Отправлено: {sent}, ошибок: {failed}"
        elif command == "/codes":
            answer = "Промокодов пока нет." if not old_codes else "Найденные промокоды:\n" + "\n".join(sorted(old_codes))

        elif command == "/time":
            answer = "Следующая проверка: " + next_check().strftime("%H:%M")

        elif command == "/status":
            answer = "Бот работает! 💜"

        else:
            answer = "Неизвестная команда. Напиши /help"

        send_to(chat_id, answer)
def next_check():
    now = datetime.now(TZ)

    for hour in range(1, 24, 2):
        target = now.replace(
            hour=hour, minute=3, second=0, microsecond=0
        )
        if target > now:
            return target

    tomorrow = now.date() + timedelta(days=1)
    return datetime.combine(tomorrow, time(1, 3), tzinfo=TZ)

print("Загружаю промокоды...", flush=True)
old_codes = get_codes()
paused = False
send("Бот запущен! Проверяю промокоды StandKnife.")
print("Бот работает по расписанию Киева.", flush=True)

while True:
    target = next_check()
    print("Следующая проверка:", target.strftime("%H:%M"), flush=True)

    while datetime.now(TZ) < target:
        try:
            check_commands()
        except Exception as e:
            print("Ошибка команд:", e, flush=True)
        clock.sleep(1)
    try:
        new_codes = get_codes() - old_codes

        for code in sorted(new_codes):
            for subscriber_id in list(subscribers):
                try:
                    send_to(subscriber_id, "Новый промокод StandKnife:\n" + code)
                except Exception as e:
                    print("Ошибка отправки:", e, flush=True)

            print("Новый код:", code, flush=True)

        old_codes.update(new_codes)
        with open("promocodes.json", "w") as f:
            json.dump(sorted(old_codes), f, ensure_ascii=False, indent=2)
        if new_codes:
            upload_promocodes()
        print("Проверка завершена.", flush=True)

    except Exception as e:
        print("Ошибка:", e, flush=True)
