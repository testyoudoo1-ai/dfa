import asyncio
import json
import os
import sqlite3
import aiohttp
import uuid

from aiogram import Bot, Dispatcher, types
from aiogram.filters import Command
from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton, FSInputFile
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.fsm.storage.memory import MemoryStorage

MAIN_BOT_TOKEN = "8742087038:AAF6S7U6C-wlz6JhZ8ShXsZvcMDhYB-VhAw"
ADMIN_BOT_TOKEN = "8879228658:AAHbC2b8eQ7ibdxzHmKm6SqnCe-trTdh5_E"
CRYPTO_PAY_TOKEN = "602728:AA01nhiC6yMLvnQbsDb0F2xzaVRU4NSDDoU"

ADMIN_IDS = [7775430939]

PRODUCT_PRICE = 1.0
PRODUCT_NAME = "🇷🇺 YouDo"

DB_FILE = "shop.db"
PHOTO_FILE = "photo.json"
FILES_DIR = "goods"
CRYPTO_API = "https://pay.crypt.bot/api"

os.makedirs(FILES_DIR, exist_ok=True)

main_bot = Bot(token=MAIN_BOT_TOKEN)
admin_bot = Bot(token=ADMIN_BOT_TOKEN)

main_dp = Dispatcher(storage=MemoryStorage())
admin_dp = Dispatcher(storage=MemoryStorage())


class DepositState(StatesGroup):
    waiting_amount = State()


class AdsState(StatesGroup):
    waiting_text = State()


def db():
    conn = sqlite3.connect(DB_FILE)
    cur = conn.cursor()

    cur.execute("""
    CREATE TABLE IF NOT EXISTS users (
        user_id INTEGER PRIMARY KEY,
        balance REAL DEFAULT 0,
        orders_sum REAL DEFAULT 0
    )
    """)

    cur.execute("""
    CREATE TABLE IF NOT EXISTS invoices (
        invoice_id INTEGER PRIMARY KEY,
        user_id INTEGER,
        amount REAL,
        status TEXT DEFAULT 'active'
    )
    """)

    cur.execute("""
    CREATE TABLE IF NOT EXISTS goods (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        file_path TEXT,
        file_name TEXT,
        status TEXT DEFAULT 'available',
        buyer_id INTEGER DEFAULT NULL
    )
    """)

    cur.execute("""
    CREATE TABLE IF NOT EXISTS orders (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER,
        product_name TEXT,
        price REAL,
        file_name TEXT
    )
    """)

    conn.commit()
    conn.close()


def add_user(user_id):
    conn = sqlite3.connect(DB_FILE)
    cur = conn.cursor()
    cur.execute("INSERT OR IGNORE INTO users (user_id) VALUES (?)", (user_id,))
    conn.commit()
    conn.close()


def get_all_users():
    conn = sqlite3.connect(DB_FILE)
    cur = conn.cursor()
    cur.execute("SELECT user_id FROM users")
    users = [row[0] for row in cur.fetchall()]
    conn.close()
    return users


def get_balance(user_id):
    add_user(user_id)
    conn = sqlite3.connect(DB_FILE)
    cur = conn.cursor()
    cur.execute("SELECT balance FROM users WHERE user_id = ?", (user_id,))
    balance = cur.fetchone()[0]
    conn.close()
    return balance


def add_balance(user_id, amount):
    conn = sqlite3.connect(DB_FILE)
    cur = conn.cursor()
    cur.execute("UPDATE users SET balance = balance + ? WHERE user_id = ?", (amount, user_id))
    conn.commit()
    conn.close()


def remove_balance(user_id, amount):
    conn = sqlite3.connect(DB_FILE)
    cur = conn.cursor()
    cur.execute(
        "UPDATE users SET balance = balance - ?, orders_sum = orders_sum + ? WHERE user_id = ?",
        (amount, amount, user_id)
    )
    conn.commit()
    conn.close()


def save_invoice(invoice_id, user_id, amount):
    conn = sqlite3.connect(DB_FILE)
    cur = conn.cursor()
    cur.execute(
        "INSERT OR REPLACE INTO invoices VALUES (?, ?, ?, ?)",
        (invoice_id, user_id, amount, "active")
    )
    conn.commit()
    conn.close()


def get_invoice(invoice_id):
    conn = sqlite3.connect(DB_FILE)
    cur = conn.cursor()
    cur.execute("SELECT user_id, amount, status FROM invoices WHERE invoice_id = ?", (invoice_id,))
    result = cur.fetchone()
    conn.close()
    return result


def mark_invoice_paid(invoice_id):
    conn = sqlite3.connect(DB_FILE)
    cur = conn.cursor()
    cur.execute("UPDATE invoices SET status = 'paid' WHERE invoice_id = ?", (invoice_id,))
    conn.commit()
    conn.close()


def add_good(file_path, file_name):
    conn = sqlite3.connect(DB_FILE)
    cur = conn.cursor()
    cur.execute("INSERT INTO goods (file_path, file_name) VALUES (?, ?)", (file_path, file_name))
    conn.commit()
    conn.close()


def get_stock():
    conn = sqlite3.connect(DB_FILE)
    cur = conn.cursor()
    cur.execute("SELECT COUNT(*) FROM goods WHERE status = 'available'")
    count = cur.fetchone()[0]
    conn.close()
    return count


def take_good(user_id):
    conn = sqlite3.connect(DB_FILE)
    cur = conn.cursor()

    cur.execute("SELECT id, file_path, file_name FROM goods WHERE status = 'available' ORDER BY id ASC LIMIT 1")
    good = cur.fetchone()

    if not good:
        conn.close()
        return None

    good_id, file_path, file_name = good

    cur.execute(
        "UPDATE goods SET status = 'sold', buyer_id = ? WHERE id = ?",
        (user_id, good_id)
    )

    cur.execute(
        "INSERT INTO orders (user_id, product_name, price, file_name) VALUES (?, ?, ?, ?)",
        (user_id, PRODUCT_NAME, PRODUCT_PRICE, file_name)
    )

    conn.commit()
    conn.close()

    return good_id, file_path, file_name


def cancel_good_by_filename(file_name):
    conn = sqlite3.connect(DB_FILE)
    cur = conn.cursor()

    cur.execute(
        "SELECT id, file_path FROM goods WHERE file_name = ? AND status = 'available' ORDER BY id DESC LIMIT 1",
        (file_name,)
    )

    good = cur.fetchone()

    if not good:
        conn.close()
        return False

    good_id, file_path = good

    cur.execute("DELETE FROM goods WHERE id = ?", (good_id,))
    conn.commit()
    conn.close()

    if os.path.exists(file_path):
        os.remove(file_path)

    return True


def admin_stats_data():
    conn = sqlite3.connect(DB_FILE)
    cur = conn.cursor()

    cur.execute("SELECT COUNT(*) FROM users")
    users = cur.fetchone()[0]

    cur.execute("SELECT COUNT(*) FROM invoices WHERE status = 'paid'")
    paid = cur.fetchone()[0]

    cur.execute("SELECT COALESCE(SUM(amount), 0) FROM invoices WHERE status = 'paid'")
    paid_sum = cur.fetchone()[0]

    cur.execute("SELECT COUNT(*) FROM goods WHERE status = 'available'")
    stock = cur.fetchone()[0]

    cur.execute("SELECT COUNT(*) FROM orders")
    orders = cur.fetchone()[0]

    conn.close()
    return users, paid, paid_sum, stock, orders


def save_photo(file_id):
    with open(PHOTO_FILE, "w", encoding="utf-8") as f:
        json.dump({"photo": file_id}, f)


def load_photo():
    if not os.path.exists(PHOTO_FILE):
        return None
    with open(PHOTO_FILE, "r", encoding="utf-8") as f:
        return json.load(f).get("photo")


def main_menu():
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="📌 Каталог", callback_data="catalog")],
        [
            InlineKeyboardButton(text="👤 Профиль", callback_data="profile"),
            InlineKeyboardButton(text="🆘 Помощь", callback_data="help")
        ]
    ])


def profile_menu():
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="💎 Пополнить баланс", callback_data="deposit")],
        [InlineKeyboardButton(text="📖 История заказов", callback_data="history")],
        [InlineKeyboardButton(text="⬅ Назад", callback_data="back")]
    ])


def catalog_menu():
    stock = get_stock()
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=f"🇷🇺 YouDo | {PRODUCT_PRICE}$ | {stock} шт.", callback_data="youdo")],
        [InlineKeyboardButton(text="⬅ Назад", callback_data="back")]
    ])


def deposit_menu():
    return InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(text="0.5 $", callback_data="dep_0.5"),
            InlineKeyboardButton(text="1 $", callback_data="dep_1")
        ],
        [
            InlineKeyboardButton(text="6 $", callback_data="dep_6"),
            InlineKeyboardButton(text="12 $", callback_data="dep_12")
        ],
        [InlineKeyboardButton(text="24 $", callback_data="dep_24")],
        [InlineKeyboardButton(text="✏️ Своя сумма", callback_data="custom_deposit")],
        [InlineKeyboardButton(text="⬅ Назад", callback_data="profile")]
    ])


help_menu = InlineKeyboardMarkup(inline_keyboard=[
    [InlineKeyboardButton(text="📌 Написать", url="https://t.me/scnsn")],
    [InlineKeyboardButton(text="⬅ Назад", callback_data="back")]
])


admin_menu = InlineKeyboardMarkup(inline_keyboard=[
    [InlineKeyboardButton(text="📊 Статистика", callback_data="admin_stats")],
    [InlineKeyboardButton(text="📦 Остаток товара", callback_data="admin_stock")],
    [InlineKeyboardButton(text="📢 Рассылка", callback_data="admin_ads")]
])


async def send_message(target, text, keyboard):
    photo = load_photo()
    msg = target.message if hasattr(target, "message") else target

    if photo:
        await msg.answer_photo(
            photo=photo,
            caption=text,
            reply_markup=keyboard,
            parse_mode="HTML"
        )
    else:
        await msg.answer(
            text,
            reply_markup=keyboard,
            parse_mode="HTML"
        )


async def crypto_request(method, data=None):
    headers = {"Crypto-Pay-API-Token": CRYPTO_PAY_TOKEN}

    async with aiohttp.ClientSession(headers=headers) as session:
        async with session.post(f"{CRYPTO_API}/{method}", json=data or {}) as resp:
            return await resp.json()


async def create_invoice(user_id, amount):
    result = await crypto_request("createInvoice", {
        "asset": "USDT",
        "amount": str(amount),
        "description": f"Пополнение баланса на {amount}$",
        "hidden_message": "Спасибо за оплату!",
        "payload": str(user_id)
    })

    if not result.get("ok"):
        return None

    invoice = result["result"]
    save_invoice(invoice["invoice_id"], user_id, amount)
    return invoice


async def check_invoice_status(invoice_id):
    result = await crypto_request("getInvoices", {
        "invoice_ids": str(invoice_id)
    })

    if not result.get("ok"):
        return None

    items = result["result"]["items"]
    if not items:
        return None

    return items[0]["status"]


@main_dp.message(Command("start"))
async def main_start(message: types.Message):
    add_user(message.from_user.id)
    await send_message(message, f"Привет, {message.from_user.first_name}!", main_menu())


@main_dp.message(Command("setphoto"))
async def set_photo(message: types.Message):
    if message.from_user.id not in ADMIN_IDS:
        await message.answer("❌ Нет доступа")
        return

    if not message.reply_to_message or not message.reply_to_message.photo:
        await message.answer("❌ Ответь командой /setphoto на фото")
        return

    photo = message.reply_to_message.photo[-1]
    save_photo(photo.file_id)
    await message.answer("✅ Фото установлено")


@main_dp.message(DepositState.waiting_amount)
async def custom_deposit_amount(message: types.Message, state: FSMContext):
    try:
        amount = float(message.text.replace(",", "."))
    except ValueError:
        await message.answer("❌ Введите число, например: 2.5")
        return

    if amount < 0.5:
        await message.answer("❌ Минимальная сумма пополнения 0.5 $")
        return

    await state.clear()
    invoice = await create_invoice(message.from_user.id, amount)

    if not invoice:
        await message.answer("❌ Ошибка создания счёта")
        return

    pay_menu = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="💳 Оплатить", url=invoice["pay_url"])],
        [InlineKeyboardButton(text="✅ Проверить оплату", callback_data=f"check_{invoice['invoice_id']}")],
        [InlineKeyboardButton(text="⬅ Назад", callback_data="deposit")]
    ])

    await send_message(
        message,
        f"💎 Счёт создан\n\nСумма: {amount} $\nВалюта: USDT\n\nПосле оплаты нажми «Проверить оплату».",
        pay_menu
    )


@main_dp.callback_query()
async def main_callbacks(callback: types.CallbackQuery, state: FSMContext):
    user_id = callback.from_user.id
    add_user(user_id)

    if callback.data == "back":
        await send_message(callback, "Главное меню", main_menu())

    elif callback.data == "catalog":
        await send_message(callback, "Выберите товар:", catalog_menu())

    elif callback.data == "youdo":
        stock = get_stock()

        product_menu = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="💰 Купить", callback_data="buy_youdo")],
            [InlineKeyboardButton(text="⬅ Назад", callback_data="catalog")]
        ])

        await send_message(
            callback,
            f"🇷🇺 <b>YouDo</b>\n\n💰 Цена: {PRODUCT_PRICE}$\n📦 В наличии: {stock} шт.",
            product_menu
        )

    elif callback.data == "buy_youdo":
        balance = get_balance(user_id)
        stock = get_stock()

        if stock <= 0:
            await callback.message.answer("❌ Товара нет в наличии")
            await callback.answer()
            return

        if balance < PRODUCT_PRICE:
            await callback.message.answer("❌ Недостаточно баланса")
            await callback.answer()
            return

        good = take_good(user_id)

        if not good:
            await callback.message.answer("❌ Товара нет в наличии")
            await callback.answer()
            return

        good_id, file_path, file_name = good
        remove_balance(user_id, PRODUCT_PRICE)

        await callback.message.answer("✅ Покупка успешна, файл ниже:")
        await main_bot.send_document(
            chat_id=user_id,
            document=FSInputFile(file_path, filename=file_name)
        )

        for admin_id in ADMIN_IDS:
            try:
                await admin_bot.send_message(
                    admin_id,
                    f"🛒 Новый заказ\n\n"
                    f"Пользователь: <code>{user_id}</code>\n"
                    f"Товар: {PRODUCT_NAME}\n"
                    f"Файл: {file_name}\n"
                    f"Цена: {PRODUCT_PRICE}$\n\n"
                    f"📦 Осталось: {get_stock()} шт.",
                    parse_mode="HTML"
                )
            except:
                pass

    elif callback.data == "profile":
        balance = get_balance(user_id)

        text = f"""
<b>Профиль {callback.from_user.first_name} 🔨</b>

ID: <code>{user_id}</code>

Баланс: {balance} $
Сумма заказов: 0 $
"""

        await send_message(callback, text, profile_menu())

    elif callback.data == "deposit":
        await send_message(callback, "💎 Выберите сумму пополнения:", deposit_menu())

    elif callback.data == "custom_deposit":
        await state.set_state(DepositState.waiting_amount)
        await callback.message.answer("Введите сумму пополнения от 0.5 $:")

    elif callback.data.startswith("dep_"):
        amount = float(callback.data.replace("dep_", ""))
        invoice = await create_invoice(user_id, amount)

        if not invoice:
            await callback.message.answer("❌ Ошибка создания счёта")
            await callback.answer()
            return

        pay_menu = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="💳 Оплатить", url=invoice["pay_url"])],
            [InlineKeyboardButton(text="✅ Проверить оплату", callback_data=f"check_{invoice['invoice_id']}")],
            [InlineKeyboardButton(text="⬅ Назад", callback_data="deposit")]
        ])

        await send_message(
            callback,
            f"💎 Счёт создан\n\nСумма: {amount} $\nВалюта: USDT\n\nПосле оплаты нажми «Проверить оплату».",
            pay_menu
        )

    elif callback.data.startswith("check_"):
        invoice_id = int(callback.data.replace("check_", ""))
        invoice_data = get_invoice(invoice_id)

        if not invoice_data:
            await callback.message.answer("❌ Счёт не найден")
            await callback.answer()
            return

        inv_user_id, amount, local_status = invoice_data

        if local_status == "paid":
            await callback.message.answer("✅ Этот счёт уже был зачислен")
            await callback.answer()
            return

        status = await check_invoice_status(invoice_id)

        if status == "paid":
            add_balance(inv_user_id, amount)
            mark_invoice_paid(invoice_id)
            await send_message(callback, f"✅ Оплата найдена!\n\nБаланс пополнен на {amount} $", main_menu())
        else:
            await callback.message.answer("❌ Оплата пока не найдена")

    elif callback.data == "history":
        await send_message(callback, "📖 У вас пока нет заказов", profile_menu())

    elif callback.data == "help":
        await send_message(
            callback,
            "👨‍💻 Спокойно, всё решим.\n\n"
            "🕘 Ответ в течение 5–30 минут\n"
            "📦 Перешли файлы и чек из бота",
            help_menu
        )

    await callback.answer()


def is_admin(user_id):
    return user_id in ADMIN_IDS


@admin_dp.message(Command("start"))
async def admin_start(message: types.Message):
    if not is_admin(message.from_user.id):
        await message.answer("❌ Нет доступа")
        return

    await message.answer(
        "👑 Админ-панель\n\n"
        "/give — ответом на TXT добавить товар\n"
        "/cancel — ответом на TXT убрать товар\n"
        "/ads — сделать рассылку\n"
        "/stats — статистика\n"
        "/stock — остаток товара",
        reply_markup=admin_menu
    )


@admin_dp.message(Command("stats"))
async def admin_stats_cmd(message: types.Message):
    if not is_admin(message.from_user.id):
        return

    users, paid, paid_sum, stock, orders = admin_stats_data()

    await message.answer(
        f"📊 Статистика\n\n"
        f"👥 Пользователей: {users}\n"
        f"💰 Оплаченных чеков: {paid}\n"
        f"💵 Сумма оплат: {paid_sum}$\n"
        f"📦 В наличии: {stock} шт.\n"
        f"🛒 Покупок: {orders}"
    )


@admin_dp.message(Command("stock"))
async def admin_stock_cmd(message: types.Message):
    if not is_admin(message.from_user.id):
        return

    await message.answer(f"📦 В наличии: {get_stock()} шт.")


@admin_dp.message(Command("give"))
async def give_file(message: types.Message):
    if not is_admin(message.from_user.id):
        await message.answer("❌ Нет доступа")
        return

    if not message.reply_to_message or not message.reply_to_message.document:
        await message.answer("❌ Ответь командой /give на TXT файл")
        return

    doc = message.reply_to_message.document

    if not doc.file_name.endswith(".txt"):
        await message.answer("❌ Можно добавлять только .txt файлы")
        return

    unique_name = f"{uuid.uuid4()}_{doc.file_name}"
    file_path = os.path.join(FILES_DIR, unique_name)

    file = await admin_bot.get_file(doc.file_id)
    await admin_bot.download_file(file.file_path, file_path)

    add_good(file_path, doc.file_name)

    await message.answer(
        f"✅ Товар добавлен\n\n"
        f"Файл: {doc.file_name}\n"
        f"📦 Теперь в наличии: {get_stock()} шт."
    )


@admin_dp.message(Command("cancel"))
async def cancel_file(message: types.Message):
    if not is_admin(message.from_user.id):
        await message.answer("❌ Нет доступа")
        return

    if not message.reply_to_message or not message.reply_to_message.document:
        await message.answer("❌ Ответь командой /cancel на TXT файл")
        return

    doc = message.reply_to_message.document

    if not doc.file_name.endswith(".txt"):
        await message.answer("❌ Можно убирать только .txt файлы")
        return

    result = cancel_good_by_filename(doc.file_name)

    if not result:
        await message.answer("❌ Такой TXT не найден в наличии")
        return

    await message.answer(
        f"✅ Товар убран\n\n"
        f"Файл: {doc.file_name}\n"
        f"📦 Теперь в наличии: {get_stock()} шт."
    )


@admin_dp.message(Command("ads"))
async def ads_start(message: types.Message, state: FSMContext):
    if not is_admin(message.from_user.id):
        await message.answer("❌ Нет доступа")
        return

    await state.set_state(AdsState.waiting_text)
    await message.answer("Напиши текст рассылки:")


@admin_dp.message(AdsState.waiting_text)
async def ads_send(message: types.Message, state: FSMContext):
    if not is_admin(message.from_user.id):
        return

    await state.clear()

    users = get_all_users()
    sent = 0
    failed = 0

    for user_id in users:
        try:
            await main_bot.send_message(user_id, message.text)
            sent += 1
            await asyncio.sleep(0.05)
        except:
            failed += 1

    await message.answer(
        f"✅ Рассылка завершена\n\n"
        f"Отправлено: {sent}\n"
        f"Ошибок: {failed}"
    )


@admin_dp.callback_query()
async def admin_callbacks(callback: types.CallbackQuery, state: FSMContext):
    if not is_admin(callback.from_user.id):
        await callback.answer("Нет доступа", show_alert=True)
        return

    if callback.data == "admin_stats":
        users, paid, paid_sum, stock, orders = admin_stats_data()

        await callback.message.answer(
            f"📊 Статистика\n\n"
            f"👥 Пользователей: {users}\n"
            f"💰 Оплаченных чеков: {paid}\n"
            f"💵 Сумма оплат: {paid_sum}$\n"
            f"📦 В наличии: {stock} шт.\n"
            f"🛒 Покупок: {orders}"
        )

    elif callback.data == "admin_stock":
        await callback.message.answer(f"📦 В наличии: {get_stock()} шт.")

    elif callback.data == "admin_ads":
        await state.set_state(AdsState.waiting_text)
        await callback.message.answer("Напиши текст рассылки:")

    await callback.answer()


async def main():
    db()

    await asyncio.gather(
        main_dp.start_polling(main_bot),
        admin_dp.start_polling(admin_bot)
    )


if __name__ == "__main__":
    asyncio.run(main())
