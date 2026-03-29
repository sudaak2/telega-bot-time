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

# Тільки ліги, які ймовірно працюють
WORKING_LEAGUES = {
    "ICE Hockey League": 10,           # Австрія
    "Alps Hockey League": 6,
    "Champions Hockey League": 12,
    "DEL": 12,                         # Німеччина
    "DEL 2": 8,
    "Metal Ligaen": 10,                # Данія
}

headers = {"x-rapidapi-key": API_KEY, "x-rapidapi-host": "v1.hockey.api-sports.io"}
KYIV_TZ = ZoneInfo("Europe/Kiev")

async def get_league_id(name: str):
    try:
        r = requests.get(f"{BASE_URL}/leagues", headers=headers, params={"name": name})
        data = r.json()
        if data.get("results", 0) > 0:
            return data["response"][0]["id"]
    except:
        pass
    return None

async def fetch_upcoming_matches(league_id: int):
    today = datetime.now(KYIV_TZ).date()
    end_date = today + timedelta(days=14)
    params = {"league": league_id, "from": today.strftime("%Y-%m-%d"), "to": end_date.strftime("%Y-%m-%d")}
    try:
        r = requests.get(f"{BASE_URL}/games", headers=headers, params=params)
        return r.json().get("response", [])
    except:
        return []

async def schedule_reminders():
    print("🔄 Оновлюємо розклад матчів (тільки робочі ліги)...")
    for league_name, hours in WORKING_LEAGUES.items():
        league_id = await get_league_id(league_name)
        if not league_id:
            print(f"⚠️ Ліга '{league_name}' не знайдена в API.")
            continue

        matches = await fetch_upcoming_matches(league_id)
        count = 0
        for match in matches:
            if match.get("status", {}).get("short") != "NS":
                continue
            try:
                start_utc = datetime.fromtimestamp(match["timestamp"], tz=ZoneInfo("UTC"))
                start_kyiv = start_utc.astimezone(KYIV_TZ)
                reminder_time = start_kyiv - timedelta(hours=hours)

                if reminder_time > datetime.now(KYIV_TZ):
                    scheduler.add_job(
                        send_reminder,
                        "date",
                        run_date=reminder_time,
                        args=[match, league_name, hours],
                        id=f"match_{match['id']}",
                        replace_existing=True
                    )
                    count += 1
            except:
                continue
        print(f"✅ {league_name}: заплановано {count} нагадувань")

async def send_reminder(match, league_name, hours):
    home = match["teams"]["home"]["name"]
    away = match["teams"]["away"]["name"]
    date_str = match.get("date", "невідомо")

    text = f"""
⚠️ <b>НАГАДУВАННЯ (за {hours} годин)</b>

🏒 {league_name}
{home} — {away}

🕒 {date_str} (Київ)
    """.strip()

    await bot.send_message(chat_id=CHAT_ID, text=text, parse_mode="HTML")

@dp.message()
async def handle_message(message: Message):
    if message.chat.id != CHAT_ID:
        return

    if message.text == "/start":
        await message.answer("✅ Бот запущений!\n\nВикористовую тільки ліги, які є в API-Sports.\n\nКоманди:\n/leagues — перевірити доступні ліги\n/next — найближчі матчі (поки порожньо)")
    elif message.text == "/leagues":
        await message.answer("🔍 Доступні ліги в цьому боті:\n" + "\n".join([f"• {name}" for name in WORKING_LEAGUES.keys()]))
    else:
        await message.answer("Напиши /start або /leagues")

async def main():
    scheduler.start()
    await schedule_reminders()
    scheduler.add_job(schedule_reminders, "interval", hours=24)
    print("🚀 Бот запущений!")
    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())