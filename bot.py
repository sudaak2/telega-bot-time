import asyncio
import os
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import requests
from aiogram import Bot, Dispatcher
from aiogram.types import Message
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from dotenv import load_dotenv

load_dotenv()

BOT_TOKEN = os.getenv("BOT_TOKEN")
API_KEY = os.getenv("API_SPORTS_KEY")
CHAT_ID = int(os.getenv("CHAT_ID"))
BASE_URL = "https://v1.hockey.api-sports.io"

bot = Bot(token=BOT_TOKEN)
dp = Dispatcher()
scheduler = AsyncIOScheduler(timezone="Europe/Kiev")

# Мапінг з твоєї таблиці (ключ = назва в API)
LEAGUE_REMINDER_HOURS = {
    "ICE Hockey League": 10,
    "EIHL": 10,
    "Metal Ligaen": 10,
    "Alps Hockey League": 6,
    "Champions Hockey League": 12,      # або "Champions League" — якщо не знайде, змініть
    "Euro Hockey Tour": 12,
    "Pro Ligasy": 6,
    "OHL": 8,
    "QMJHL": 6,
    "WHL": 6,
    "DEL": 12,
    "DEL 2": 8,
    "EHL": 10,
    "PHL": 6,
}

headers = {
    "x-rapidapi-key": API_KEY,   # API-Sports використовує цей заголовок
    "x-rapidapi-host": "v1.hockey.api-sports.io"
}

KYIV_TZ = ZoneInfo("Europe/Kiev")

async def get_league_id(league_name: str) -> int | None:
    """Отримує ID ліги по назві"""
    try:
        r = requests.get(f"{BASE_URL}/leagues", headers=headers, params={"name": league_name})
        data = r.json()
        if data.get("results") > 0:
            return data["response"][0]["id"]
    except:
        pass
    print(f"⚠️ Лігу '{league_name}' не знайдено в API. Перевір назву.")
    return None

async def fetch_upcoming_matches(league_id: int):
    """Отримує матчі на найближчі 14 днів"""
    today = datetime.now(KYIV_TZ).date()
    end_date = today + timedelta(days=14)
    params = {
        "league": league_id,
        "from": today.strftime("%Y-%m-%d"),
        "to": end_date.strftime("%Y-%m-%d")
    }
    try:
        r = requests.get(f"{BASE_URL}/games", headers=headers, params=params)
        return r.json().get("response", [])
    except:
        return []

async def schedule_reminders():
    """Планує нагадування для всіх ліг"""
    print("🔄 Оновлюємо розклад матчів...")
    for api_name, hours in LEAGUE_REMINDER_HOURS.items():
        league_id = await get_league_id(api_name)
        if not league_id:
            continue

        matches = await fetch_upcoming_matches(league_id)
        for match in matches:
            if match["status"]["short"] != "NS":  # тільки не початі
                continue

            # Час початку в UTC → Київ
            start_utc = datetime.fromtimestamp(match["timestamp"], tz=ZoneInfo("UTC"))
            start_kyiv = start_utc.astimezone(KYIV_TZ)

            reminder_time = start_kyiv - timedelta(hours=hours)

            if reminder_time > datetime.now(KYIV_TZ):
                scheduler.add_job(
                    send_reminder,
                    "date",
                    run_date=reminder_time,
                    args=[match, api_name, hours],
                    id=f"match_{match['id']}",
                    replace_existing=True
                )
                print(f"✅ Заплановано: {api_name} {match['teams']['home']['name']} - {match['teams']['away']['name']}")

async def send_reminder(match, league_name, hours):
    home = match["teams"]["home"]["name"]
    away = match["teams"]["away"]["name"]
    date_kyiv = match["date"]  # API вже дає дату

    text = f"""
⚠️ <b>НАГАДУВАННЯ (за {hours} годин)</b>

🏒 {league_name}
{home} — {away}

🕒 {date_kyiv} (Київ)
    """.strip()

    await bot.send_message(chat_id=CHAT_ID, text=text, parse_mode="HTML")

@dp.message()
async def start(message: Message):
    if message.chat.id != CHAT_ID:
        return
    await message.answer(
        "✅ Бот запущений!\n\n"
        "Я щодня о 9:00 ранку перевіряю всі ліги з твоєї таблиці і планую нагадування.\n"
        "Нагадування приходять автоматично."
    )

async def main():
    scheduler.start()
    # Перше планування відразу
    await schedule_reminders()
    # Повторюємо кожні 24 години
    scheduler.add_job(schedule_reminders, "interval", hours=24, id="daily_update")

    print("🚀 Бот запущений і готовий нагадувати!")
    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())