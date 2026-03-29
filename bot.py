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

# === ВСІ ЛІГИ З ТВОЄЇ ТАБЛИЦІ + НОВІ КРАЇНИ ===
LEAGUE_CONFIG = {
    # Австрія
    "Австрія": {"name": "Austrian ICE Hockey League", "id": "4933", "hours": 10},
    # Велика Британія
    "Велика Британія": {"name": "Elite Ice Hockey League", "id": "4381", "hours": 10},
    # Данія
    "Данія": {"name": "Danish Metal Ligaen", "id": "4930", "hours": 10},
    # Європа
    "Alps Hockey League": {"name": "Alps Hockey League", "id": "4391", "hours": 6},
    "Champions Hockey League": {"name": "Champions Hockey League", "id": "5277", "hours": 12},
    "Euro Hockey Tour": {"name": "Euro Hockey Tour", "id": None, "hours": 12},
    # Казахстан
    "Казахстан": {"name": "Kazakhstan Pro Ligasy", "id": None, "hours": 6},
    # Канада
    "Канада": [
        {"name": "Canadian OHL", "id": "5159", "hours": 8},
        {"name": "Canadian QMJHL", "id": "5161", "hours": 6},
        {"name": "Canadian WHL", "id": "5160", "hours": 6},
    ],
    # Німеччина
    "Німеччина": [
        {"name": "DEL", "id": "4925", "hours": 12},
        {"name": "DEL 2", "id": "4926", "hours": 8},
    ],
    # Норвегія
    "Норвегія": {"name": "EliteHockey Ligaen", "id": "4932", "hours": 10},
    # Польща
    "Польща": {"name": "Poland Hockey League", "id": "4928", "hours": 6},
    # Чехія
    "Чехія": {"name": "Czech Extraliga", "id": "4923", "hours": 10},
    # Словаччина
    "Словаччина": {"name": "Slovak Extraliga", "id": "4932", "hours": 10},
    # США
    "США": {"name": "NHL", "id": "4380", "hours": 12},
    # Україна
    "Україна": {"name": "Ukrainian Hockey League", "id": "4922", "hours": 8},
    # Фінляндія
    "Фінляндія": {"name": "Finnish Liiga", "id": "4931", "hours": 10},
    # Франція
    "Франція": {"name": "Ligue Magnus", "id": "4927", "hours": 10},
    # Швейцарія
    "Швейцарія": {"name": "Swiss National League", "id": "4934", "hours": 12},
    # Швеція
    "Швеція": {"name": "Swedish Hockey League", "id": "4419", "hours": 12},
    # Світ
    "Світ": {"name": "Champions Hockey League", "id": "5277", "hours": 12},
}

KYIV_TZ = ZoneInfo("Europe/Kiev")

async def get_upcoming_matches(league_id: str):
    if not league_id:
        return []
    try:
        url = f"{BASE_URL}/eventsnextleague.php?id={league_id}"
        r = requests.get(url)
        data = r.json()
        return data.get("events", [])[:30]
    except:
        return []

async def schedule_reminders():
    print("🔄 Оновлюємо розклад усіх ліг з TheSportsDB...")
    for country, config in LEAGUE_CONFIG.items():
        if isinstance(config, list):  # Канада, Німеччина
            for item in config:
                await _schedule_league(item["name"], item["id"], item["hours"])
        else:
            await _schedule_league(config["name"], config["id"], config["hours"])

async def _schedule_league(league_name: str, league_id: str, hours: int):
    if not league_id:
        print(f"⚠️ Ліга {league_name} без ID — пропускаємо")
        return

    events = await get_upcoming_matches(league_id)
    count = 0
    for event in events:
        try:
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
        await message.answer("✅ Бот повністю оновлений!\n\nДодано ВСІ ліги зі твоєї таблиці.\n\n/leagues — список активних ліг\n/next — найближчі матчі")
    elif message.text == "/leagues":
        leagues = []
        for k, v in LEAGUE_CONFIG.items():
            if isinstance(v, list):
                for item in v:
                    leagues.append(f"• {item['name']}")
            else:
                leagues.append(f"• {v['name']}")
        await message.answer("🔍 Активні ліги:\n" + "\n".join(leagues))
    elif message.text == "/next":
        await message.answer("⏳ Найближчі заплановані матчі зараз в логах Railway.\n(Щоб побачити всі — напиши мені в логах або зачекай нагадування)")
    else:
        await message.answer("Команди: /start /leagues /next")

async def main():
    scheduler.start()
    await schedule_reminders()
    scheduler.add_job(schedule_reminders, "interval", hours=24, id="daily_update")
    print("🚀 Бот запущений з ВСІМА лігами!")
    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())