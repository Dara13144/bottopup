import asyncio
import logging
import sqlite3
from datetime import datetime
from aiogram import Bot, Dispatcher, F
from aiogram.types import (
    Message, CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton,
    ReplyKeyboardMarkup, KeyboardButton, ContentType, FSInputFile
)
from aiogram.enums import ParseMode
from aiogram.client.default import DefaultBotProperties
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.filters import CommandStart, Command
from aiogram.fsm.storage.memory import MemoryStorage

# === CONFIG ===
BOT_TOKEN = "8477889473:AAFkWVmpErgSWFAPIKSau3gDALgM_I5RtRo"
ADMIN_ID = 5836800525  # Replace with your Telegram ID

ACLEDA_QR_FILE = "aba.png"
TRUEMONEY_QR_FILE = "truemoney.png"

ACLEDA_PAYMENT_LINK = "https://qr.payment.aba.com.kh/your_aba_qr_code"
TRUEMONEY_PAYMENT_LINK = "https://truemoney.page/your_truemoney_qr_code"

GAMES = {
    "Free Fire": [(85, "$1"), (170, "$2"), (530, "$5")],
    "Mobile Legends": [(86, "$1"), (172, "$2"), (503, "$5")],
    "PUBG": [(60, "$1"), (325, "$5"), (660, "$10")]
}

# === SETUP ===
logging.basicConfig(level=logging.INFO)
bot = Bot(token=BOT_TOKEN, default=DefaultBotProperties(parse_mode=ParseMode.HTML))
dp = Dispatcher(storage=MemoryStorage())

conn = sqlite3.connect("orders.db")
cursor = conn.cursor()
cursor.execute('''
CREATE TABLE IF NOT EXISTS orders (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER,
    username TEXT,
    game TEXT,
    uid TEXT,
    amount TEXT,
    proof TEXT,
    status TEXT,
    created_at TIMESTAMP
)
''')
cursor.execute('''
CREATE TABLE IF NOT EXISTS users (
    user_id INTEGER PRIMARY KEY
)
''')
conn.commit()

# === FSM STATES ===
class OrderState(StatesGroup):
    choosing_game = State()
    entering_uid = State()
    choosing_amount = State()
    waiting_payment = State()

# === TRANSLATIONS ===
def tr(msg_key):
    translations = {
        "welcome": "🎮 ស្វាគមន៍មកកាន់ Bot ទូទាត់ Diamond!\nPlease choose a game:",
        "choose_game": "🎮 សូមជ្រើសរើសហ្គេម / Please select a game:",
        "enter_uid": "🆔 សូមបញ្ចូល UID របស់អ្នក / Enter your UID or Player ID:",
        "choose_amount": "💎 សូមជ្រើសរើសកញ្ចប់ Diamond / Choose a Diamond Package:",
        "send_proof": "📤 សូមផ្ញើរូបថតបង្ហាញការទូទាត់ / Please upload payment proof (screenshot/image):",
        "invalid_image": "❗ សូមផ្ញើរូបភាពត្រឹមត្រូវ / Please send a valid image.",
        "order_submitted": "✅ ការបញ្ជាទិញរបស់អ្នកត្រូវបានដាក់បញ្ជា! / Your order has been submitted! Please wait for admin approval.",
        "new_order": "📥 <b>ការបញ្ជាទិញថ្មី</b>\n🆔 លេខ Order: <code>{order_id}</code>\n👤 អ្នកប្រើ: @{username}\n🎮 ហ្គេម: {game}\n🆔 UID: {uid}\n💎 ចំនួន: {amount}",
        "approve": "✅ អនុម័ត / Approve",
        "reject": "❌ បដិសេធ / Reject",
        "approved_user": "✅ ការបញ្ជាទិញ #{order_id} របស់អ្នកត្រូវបានអនុម័ត! / Your order #{order_id} has been approved!",
        "rejected_user": "❌ ការបញ្ជាទិញ #{order_id} របស់អ្នកត្រូវបានបដិសេធ! / Your order #{order_id} has been rejected!",
        "check_orders_empty": "📭 អ្នកមិនមានការបញ្ជាទិញទេ! / You have no orders yet.",
        "your_orders": "📄 ការបញ្ជាទិញរបស់អ្នក / Your Orders:\n",
        "broadcast_sent": "✅ សារប្រកាសបានផ្ញើជោគជ័យ / Broadcast sent successfully.",
        "access_denied": "❌ អ្នកមិនមានសិទ្ធិចូលប្រើ! / Access denied!",
        "invalid_command": "❗ សូមបញ្ចូលពាក្យបញ្ជាដែលត្រឹមត្រូវ / Please enter a valid command.",
        "auto_payment_confirmed": "✅ ការទូទាត់ស្វ័យប្រវត្តិក្នុងការបញ្ជាទិញ #{order_id} បានបញ្ចប់! / Auto payment confirmed for order #{order_id}.",
        "analytics_report": "📊 រាយការណ៍ស្ថិតិ / Analytics Report:\nសរុបការបញ្ជាទិញ: {total}\nអនុម័ត: {approved}\nរងចាំ: {pending}\n\n🎮 ការបញ្ជាទិញតាមហ្គេម / Orders by Game:\n{game_stats}",
    }
    return translations.get(msg_key, msg_key)

# === MAIN MENU KEYBOARD ===
main_menu_kb = ReplyKeyboardMarkup(
    keyboard=[
        [KeyboardButton(text="💎  Dimond "), KeyboardButton(text="🛒 Top-Up")],
        [KeyboardButton(text="📦 Check Orders")]
    ],
    resize_keyboard=True
)

# === HELPERS ===
async def send_payment_qr(chat_id: int):
    try:
        await bot.send_photo(chat_id, FSInputFile(ACLEDA_QR_FILE), caption="ABA QR Code / ABA កូដស្កេន")
        await bot.send_photo(chat_id, FSInputFile(TRUEMONEY_QR_FILE), caption="TrueMoney QR Code / TrueMoney កូដស្កេន")
    except Exception as e:
        logging.error(f"Failed to send QR code images: {e}")

async def add_user(user_id: int):
    cursor.execute("INSERT OR IGNORE INTO users (user_id) VALUES (?)", (user_id,))
    conn.commit()

# === HANDLERS ===

@dp.message(CommandStart())
async def cmd_start(message: Message, state: FSMContext):
    await add_user(message.from_user.id)
    await message.answer(tr("welcome"), reply_markup=main_menu_kb)
    await state.clear()

@dp.message(F.text == "💎 View Prices")
async def view_prices_menu(message: Message):
    prices = ""
    for game, packages in GAMES.items():
        prices += f"🎮 {game}:\n"
        for d, p in packages:
            prices += f"• {d} Diamonds — {p}\n"
        prices += "\n"
    await message.answer(prices)

@dp.message(F.text == "🛒 Top-Up")
async def start_topup_menu(message: Message, state: FSMContext):
    buttons = [[InlineKeyboardButton(text=game, callback_data=f"game_{game}")] for game in GAMES]
    await message.answer(tr("choose_game"), reply_markup=InlineKeyboardMarkup(inline_keyboard=buttons))
    await state.set_state(OrderState.choosing_game)

@dp.message(F.text == "📦 Check My Orders")
async def check_orders_menu(message: Message):
    await message_check_orders(message)

@dp.message(Command("menu"))
async def show_menu_command(message: Message):
    await message.answer("Main Menu:", reply_markup=main_menu_kb)

@dp.callback_query(F.data.startswith("game_"))
async def callback_game_selected(call: CallbackQuery, state: FSMContext):
    game = call.data.split("_", maxsplit=1)[1]
    await state.update_data(game=game)
    await call.message.answer(tr("enter_uid"))
    await state.set_state(OrderState.entering_uid)
    await call.answer()

@dp.message(OrderState.choosing_game)
async def message_choose_game_invalid(message: Message):
    await message.answer(tr("choose_game"))

@dp.message(OrderState.entering_uid)
async def message_enter_uid(message: Message, state: FSMContext):
    await state.update_data(uid=message.text)
    data = await state.get_data()
    game = data['game']
    buttons = [
        [InlineKeyboardButton(text=f"{d} Diamonds - {p}", callback_data=f"amount_{d}_{p}")]
        for d, p in GAMES[game]
    ]
    await message.answer(tr("choose_amount"), reply_markup=InlineKeyboardMarkup(inline_keyboard=buttons))
    await state.set_state(OrderState.choosing_amount)

@dp.callback_query(F.data.startswith("amount_"))
async def callback_amount_selected(call: CallbackQuery, state: FSMContext):
    _, diamonds, price = call.data.split("_")
    await state.update_data(amount=f"{diamonds} Diamonds - {price}")

    await call.message.answer(tr("send_proof"))
    await send_payment_qr(call.from_user.id)

    payment_text = (
        f"💳 <b>Payment Links / លីងទូទាត់</b>:\n"
        f"• ABA: <a href='{ACLEDA_PAYMENT_LINK}'>Click to Pay ABA</a>\n"
        f"• TrueMoney: <a href='{TRUEMONEY_PAYMENT_LINK}'>Click to Pay TrueMoney</a>"
    )
    await bot.send_message(call.from_user.id, payment_text, parse_mode=ParseMode.HTML)

    await state.set_state(OrderState.waiting_payment)
    await call.answer()

@dp.message(OrderState.waiting_payment, F.content_type == ContentType.PHOTO)
async def message_payment_proof(message: Message, state: FSMContext):
    data = await state.get_data()
    user = message.from_user
    proof_file_id = message.photo[-1].file_id

    cursor.execute(
        "INSERT INTO orders (user_id, username, game, uid, amount, proof, status, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
        (user.id, user.username or "", data["game"], data["uid"], data["amount"], proof_file_id, "Pending", datetime.now())
    )
    conn.commit()
    order_id = cursor.lastrowid

    caption = (
        f"📥 <b>New Order #{order_id}</b>\n"
        f"👤 User ID: <code>{user.id}</code>\n"
        f"🆔 Username: @{user.username or 'N/A'}\n"
        f"🎮 Game: {data['game']}\n"
        f"🆔 UID: {data['uid']}\n"
        f"💎 Amount: {data['amount']}"
    )

    buttons = [
        [
            InlineKeyboardButton(text=tr("approve"), callback_data=f"approve_{order_id}"),
            InlineKeyboardButton(text=tr("reject"), callback_data=f"reject_{order_id}"),
        ]
    ]
    await bot.send_photo(ADMIN_ID, photo=proof_file_id, caption=caption, reply_markup=InlineKeyboardMarkup(inline_keyboard=buttons))
    await message.answer(tr("order_submitted"))
    await state.clear()

@dp.message(OrderState.waiting_payment)
async def message_invalid_proof(message: Message):
    await message.answer(tr("invalid_image"))

@dp.callback_query(F.data.startswith("approve_"))
async def callback_approve_order(call: CallbackQuery):
    order_id = int(call.data.split("_")[1])
    cursor.execute("UPDATE orders SET status = 'Approved' WHERE id=?", (order_id,))
    conn.commit()
    cursor.execute("SELECT user_id FROM orders WHERE id=?", (order_id,))
    user_id = cursor.fetchone()[0]
    await bot.send_message(user_id, tr("approved_user").format(order_id=order_id))
    await call.message.edit_caption(call.message.caption + "\n\n✅ Approved / អនុម័ត")
    await call.answer()

@dp.callback_query(F.data.startswith("reject_"))
async def callback_reject_order(call: CallbackQuery):
    order_id = int(call.data.split("_")[1])
    cursor.execute("UPDATE orders SET status = 'Rejected' WHERE id=?", (order_id,))
    conn.commit()
    cursor.execute("SELECT user_id FROM orders WHERE id=?", (order_id,))
    user_id = cursor.fetchone()[0]
    await bot.send_message(user_id, tr("rejected_user").format(order_id=order_id))
    await call.message.edit_caption(call.message.caption + "\n\n❌ Rejected / បដិសេធ")
    await call.answer()

@dp.message(Command("myorders"))
async def message_check_orders(message: Message):
    cursor.execute("SELECT id, game, amount, status FROM orders WHERE user_id=? ORDER BY created_at DESC LIMIT 10", (message.from_user.id,))
    rows = cursor.fetchall()
    if not rows:
        await message.answer(tr("check_orders_empty"))
        return
    text = tr("your_orders")
    for r in rows:
        text += f"#{r[0]} | {r[1]} | {r[2]} | <b>{r[3]}</b>\n"
    await message.answer(text)

@dp.message(Command("broadcast"))
async def message_broadcast(message: Message):
    if message.from_user.id != ADMIN_ID:
        await message.answer(tr("access_denied"))
        return
    text = message.text.removeprefix("/broadcast").strip()
    if not text:
        await message.answer("❗ Usage: /broadcast <message>")
        return
    cursor.execute("SELECT DISTINCT user_id FROM users")
    users = cursor.fetchall()
    count = 0
    for (uid,) in users:
        try:
            await bot.send_message(uid, f"📢 Broadcast:\n{text}")
            count += 1
        except:
            pass
    await message.answer(f"{count} user(s) received the broadcast.\n✅ {tr('broadcast_sent')}")

async def simulate_payment_checker():
    while True:
        await asyncio.sleep(60)
        cursor.execute("SELECT id, user_id FROM orders WHERE status = 'Pending'")
        pending_orders = cursor.fetchall()
        for order_id, user_id in pending_orders:
            cursor.execute("UPDATE orders SET status = 'AutoPaid' WHERE id=?", (order_id,))
            conn.commit()
            await bot.send_message(user_id, tr("auto_payment_confirmed").format(order_id=order_id))
            await bot.send_message(ADMIN_ID, f"💰 Auto payment detected for order #{order_id}")

async def main():
    logging.info("Bot started!")
    asyncio.create_task(simulate_payment_checker())
    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())
