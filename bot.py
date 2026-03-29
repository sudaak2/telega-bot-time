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
CHAT_ID = int(os.getenv("CHAT_ID"))
BASE_URL = "https://www.thesportsdb.com/api/v1/json/3"

bot = Bot(token=BOT_TOKEN)
dp = Dispatcher()
scheduler = AsyncIOScheduler(timezone="Europe/Kiev")

# Ліги, які добре підтримуються в TheSportsDB (назва для API)
LEAGUE_CONFIG = {
    "ICE Hockey League": {"id": "4390", "hours": 10},      # Австрія (приклад ID, перевіримо)
    "Alps Hockey League": {"id": "4391", "hours": 6},
    "DEL": {"id": "4387", "hours": 12},                    # Німеччина
    "DEL 2": {"id": "4388", "hours": 8},
    "Metal Ligaen": {"id": "4392", "hours": 10},           # Данія
    "Champions Hockey League": {"id": None, "hours": 12},  # Міжнародна
    # Додай сюди інші, якщо знайдеш ID на thesportsdb.com
}

KYIV_TZ = ZoneInfo("Europe/Kiev")

async def get_upcoming_matches(league_id: str):
    """Отримує матчі з TheSportsDB"""
    try:
        url = f"{BASE_URL}/eventsnextleague.php?id={league_id}"
        r = requests.get(url)
        data = r.json()
        return data.get("events", [])[:20]  # найближчі 20 подій
    except:
        return []

async def schedule_reminders():
    print("🔄 Оновлюємо розклад з TheSportsDB...")
    for league_name, config in LEAGUE_CONFIG.items():
        league_id = config["id"]
        hours = config["hours"]
        if not league_id:
            print(f"⚠️ Ліга {league_name} без ID — пропускаємо")
            continue

        events = await get_upcoming_matches(league_id)
        count = 0
        for event in events:
            try:
                # TheSportsDB формат дати: "2026-03-31 20:00:00"
                date_str = event["dateEvent"] + " " + event.get("strTime", "20:00:00")
                start_kyiv = datetime.strptime(date_str, "%Y-%m-%d %H:%M:%S").replace(tzinfo=KYIV_TZ)
                reminder_time = start_kyiv - timedelta(hours=hours)

                if reminder_time > datetime.now(KYIV_TZ):
                    scheduler.add_job(
                        send_reminder,
                        "date",
                        run_date=reminder_time,
                        args=[event, league_name, hours],
                        id=f"event_{event['idEvent']}",
                        replace_existing=True
                    )
                    count += 1
            except:
                continue
        print(f"✅ {league_name}: заплановано {count} нагадувань")

async def send_reminder(event, league_name, hours):
    home = event.get("strHomeTeam", "???")
    away = event.get("strAwayTeam", "???")
    date_str = event.get("dateEvent", "невідомо")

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
        await message.answer("✅ Бот запущений!\n\nТепер використовуємо TheSportsDB (безкоштовний).\n\n/leagues — список ліг\n/next — найближчі матчі")
    elif message.text == "/leagues":
        await message.answer("🔍 Ліги в боті:\n" + "\n".join(LEAGUE_CONFIG.keys()))
    else:
        await message.answer("Доступні команди: /start , /leagues")

async def main():
    scheduler.start()
    await schedule_reminders()
    scheduler.add_job(schedule_reminders, "interval", hours=24)
    print("🚀 Бот запущений на TheSportsDB!")
    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())