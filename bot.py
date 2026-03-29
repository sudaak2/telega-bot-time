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

# === НОВИЙ РОЗШИРЕНИЙ МАПІНГ (всі твої ліги + нові країни) ===
LEAGUE_CONFIG = {
    # Австрія
    "Австрія": {"api_name": "ICE Hockey League", "hours": 10},
    # Велика Британія
    "Велика Британія": {"api_name": "Elite Ice Hockey League", "hours": 10},
    # Данія
    "Данія": {"api_name": "Metal Ligaen", "hours": 10},
    # Європа
    "Alps Hockey League": {"api_name": "Alps Hockey League", "hours": 6},
    "Champions Hockey League": {"api_name": "Champions Hockey League", "hours": 12},
    "Euro Hockey Tour": {"api_name": "Euro Hockey Tour", "hours": 12},
    # Казахстан
    "Казахстан": {"api_name": "Kazakhstan Pro Ligasy", "hours": 6},
    # Канада
    "Канада": [
        {"api_name": "OHL", "hours": 8},
        {"api_name": "Ontario Hockey League", "hours": 8},
        {"api_name": "QMJHL", "hours": 6},
        {"api_name": "WHL", "hours": 6},
    ],
    # Німеччина
    "Німеччина": [
        {"api_name": "DEL", "hours": 12},
        {"api_name": "DEL 2", "hours": 8},
    ],
    # Норвегія
    "Норвегія": {"api_name": "EHL", "hours": 10},          # GET-Ligaen / EliteHockey Ligaen
    # Польща
    "Польща": {"api_name": "PHL", "hours": 6},
    # === НОВІ КРАЇНИ ===
    "Чехія": {"api_name": "Extraliga", "hours": 10},
    "Словаччина": {"api_name": "Extraliga", "hours": 10},  # Slovak Extraliga
    "США": {"api_name": "NHL", "hours": 12},               # основна ліга США
    "Україна": {"api_name": "UHL", "hours": 8},            # Ukrainian Hockey League
    "Фінляндія": {"api_name": "Liiga", "hours": 10},
    "Франція": {"api_name": "Ligue Magnus", "hours": 10},
    "Швейцарія": {"api_name": "National League", "hours": 12},
    "Швеція": {"api_name": "SHL", "hours": 12},
    "Світ": {"api_name": "Champions Hockey League", "hours": 12},  # міжнародні
}

headers = {
    "x-rapidapi-key": API_KEY,
    "x-rapidapi-host": "v1.hockey.api-sports.io"
}

KYIV_TZ = ZoneInfo("Europe/Kiev")

async def get_league_id(league_key: str):
    """Покращений пошук: спочатку точна назва, потім по країні, потім частковий пошук"""
    config = LEAGUE_CONFIG.get(league_key)
    if not config:
        return None

    # Якщо список ліг (як для Канади/Німеччини)
    if isinstance(config, list):
        for item in config:
            lid = await _find_league(item["api_name"])
            if lid:
                return lid, item["hours"]
        return None, None

    api_name = config["api_name"]
    hours = config["hours"]

    league_id = await _find_league(api_name)
    if league_id:
        return league_id, hours
    return None, None

async def _find_league(name: str):
    """Внутрішній пошук по API"""
    # 1. Точний пошук по назві
    try:
        r = requests.get(f"{BASE_URL}/leagues", headers=headers, params={"name": name})
        data = r.json()
        if data.get("results", 0) > 0:
            return data["response"][0]["id"]
    except:
        pass

    # 2. Пошук по країні (для випадків типу "Чехія" → Extraliga)
    country_map = {
        "Чехія": "Czech Republic",
        "Словаччина": "Slovakia",
        "Україна": "Ukraine",
        "Фінляндія": "Finland",
        "Франція": "France",
        "Швейцарія": "Switzerland",
        "Швеція": "Sweden",
        "Норвегія": "Norway",
    }
    country = country_map.get(name)
    if country:
        try:
            r = requests.get(f"{BASE_URL}/leagues", headers=headers, params={"country": country})
            data = r.json()
            if data.get("results", 0) > 0:
                for league in data["response"]:
                    if "extraliga" in league["name"].lower() or "liiga" in league["name"].lower() or "shl" in league["name"].lower():
                        return league["id"]
        except:
            pass

    print(f"⚠️ Лігу '{name}' не знайдено навіть після альтернативного пошуку.")
    return None

# ... (решта коду без змін: fetch_upcoming_matches, schedule_reminders, send_reminder, start, main)

async def fetch_upcoming_matches(league_id: int):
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
    except Exception as e:
        print(f"Помилка запиту матчів: {e}")
        return []

async def schedule_reminders():
    print("🔄 Оновлюємо розклад матчів...")
    for league_key, config in LEAGUE_CONFIG.items():
        if isinstance(config, list):  # Канада / Німеччина
            for item in config:
                league_id, hours = await get_league_id(league_key)  # вже оброблено
                if league_id:
                    await _schedule_for_league(league_id, item["api_name"], hours)
        else:
            league_id, hours = await get_league_id(league_key)
            if league_id:
                await _schedule_for_league(league_id, config["api_name"], hours)

async def _schedule_for_league(league_id: int, league_name: str, hours: int):
    matches = await fetch_upcoming_matches(league_id)
    for match in matches:
        if match["status"]["short"] != "NS":
            continue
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
            print(f"✅ Заплановано: {league_name} {match['teams']['home']['name']} — {match['teams']['away']['name']}")

async def send_reminder(match, league_name, hours):
    home = match["teams"]["home"]["name"]
    away = match["teams"]["away"]["name"]
    date_kyiv = match.get("date", "невідомо")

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
    await message.answer("✅ Бот запущений і готовий! Я тепер використовую точні назви ліг з API-Sports.")

async def main():
    scheduler.start()
    await schedule_reminders()
    scheduler.add_job(schedule_reminders, "interval", hours=24, id="daily_update")
    print("🚀 Бот запущений і готовий нагадувати!")
    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())