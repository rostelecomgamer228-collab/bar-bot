import asyncio
import aiosqlite
from datetime import datetime
from aiogram import Bot, Dispatcher, F
from aiogram.types import Message, CallbackQuery
from aiogram.utils.keyboard import InlineKeyboardBuilder
from aiogram.fsm.state import State, StatesGroup
from aiogram.fsm.context import FSMContext

import os
TOKEN = os.getenv("TOKEN")
ADMINS = [5212463824]  # ← ВСТАВЬ СВОЙ TELEGRAM ID

bot = Bot(token=TOKEN)
dp = Dispatcher()

# ---------------- ТОВАРЫ ----------------

PRODUCTS = {
    "Пиво": ["Ламбик Крик","Хефевайцен","Лагер Хейль","Сидр","Стаут"],
    "Фрукты": ["Апельсин","Лимон","Лайм","Яблоки","Мята"],
    "Кофе": ["Кофе Зерна"],
    "Пюре": ["Пюре ананас","Пюре персик","Пюре клубника","Пюре малина"],
    "Молоко": [
        "Молоко кокос",
        "Молоко банан",
        "Молоко миндаль",
        "Сливки 10%",
        "Яичный белок"
    ],
    "Премиксы": ["Премикс вишня-малина","Премикс манго-маракуя"],
    "Вина красные": [
        "Квезани Киндзмараули","Квезани Саперави",
        "Чинебули Киндзмараули","Чинебули Саперави",
        "Чинебули Алазанская Долина кр.",
        "Луизелла Санджовезе",
        "Тагуа-Тагуа Карменер Матарча кр."
    ],
    "Вина белые": [
        "Чинебули Алазанская Долина бел.",
        "Чинебули Ркацетели",
        "Асканелли Квеври",
        "Соус Атлантик Пиногриджо",
        "Квезани Цинандали",
        "Петула Винью Верде",
        "Петула Винью Верде роз.",
        "Адагум Рислинг"
    ],
    "Вино игристое": ["Проветто Брют","Голу Брют"]
}

STANDARD_REASONS = ["Порча","Сроки хранения","Кухня","Слив","Пролив"]

# ---------------- СОСТОЯНИЯ ----------------

class WriteOff(StatesGroup):
    choosing_category = State()
    choosing_product = State()
    entering_quantity = State()
    choosing_reason = State()
    entering_custom_reason = State()
    confirming = State()

# ---------------- БАЗА ----------------

async def init_db():
    async with aiosqlite.connect("bar.db") as db:
        await db.execute("""
        CREATE TABLE IF NOT EXISTS writeoffs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER,
            username TEXT,
            product TEXT,
            category TEXT,
            quantity REAL,
            reason TEXT,
            date TEXT
        )
        """)
        await db.commit()

# ---------------- СТАРТ ----------------

@dp.message(F.text == "/start")
async def start(message: Message):
    kb = InlineKeyboardBuilder()
    kb.button(text="➕ Новое списание", callback_data="new")
    await message.answer("Выберите действие:", reply_markup=kb.as_markup())

# ---------------- КАТЕГОРИИ ----------------

@dp.callback_query(F.data == "new")
async def choose_category(callback: CallbackQuery, state: FSMContext):
    kb = InlineKeyboardBuilder()
    for cat in PRODUCTS.keys():
        kb.button(text=cat, callback_data=f"cat:{cat}")
    kb.adjust(2)
    await callback.message.answer("Выберите категорию:", reply_markup=kb.as_markup())
    await state.set_state(WriteOff.choosing_category)

@dp.callback_query(F.data.startswith("cat:"))
async def choose_product(callback: CallbackQuery, state: FSMContext):
    category = callback.data.split(":")[1]
    await state.update_data(category=category)

    kb = InlineKeyboardBuilder()
    for product in PRODUCTS[category]:
        kb.button(text=product, callback_data=f"prod:{product}")
    kb.adjust(2)

    await callback.message.answer("Выберите товар:", reply_markup=kb.as_markup())
    await state.set_state(WriteOff.choosing_product)

# ---------------- КОЛИЧЕСТВО ----------------

@dp.callback_query(F.data.startswith("prod:"))
async def enter_quantity(callback: CallbackQuery, state: FSMContext):
    product = callback.data.split(":",1)[1]
    await state.update_data(product=product)
    await callback.message.answer("Введите количество:")
    await state.set_state(WriteOff.entering_quantity)

@dp.message(WriteOff.entering_quantity)
async def choose_reason(message: Message, state: FSMContext):
    try:
        qty = float(message.text.replace(",", "."))
    except:
        await message.answer("Введите корректное число.")
        return

    await state.update_data(quantity=qty)

    kb = InlineKeyboardBuilder()
    for r in STANDARD_REASONS:
        kb.button(text=r, callback_data=f"reason:{r}")
    kb.button(text="✏ Своя причина", callback_data="custom_reason")
    kb.adjust(2)

    await message.answer("Выберите причину:", reply_markup=kb.as_markup())
    await state.set_state(WriteOff.choosing_reason)

# ---------------- ПРИЧИНЫ ----------------

@dp.callback_query(F.data.startswith("reason:"))
async def confirm(callback: CallbackQuery, state: FSMContext):
    reason = callback.data.split(":",1)[1]
    await state.update_data(reason=reason)
    await show_confirmation(callback.message, state)

@dp.callback_query(F.data == "custom_reason")
async def custom_reason(callback: CallbackQuery, state: FSMContext):
    await callback.message.answer("Введите свою причину:")
    await state.set_state(WriteOff.entering_custom_reason)

@dp.message(WriteOff.entering_custom_reason)
async def save_custom_reason(message: Message, state: FSMContext):
    await state.update_data(reason=message.text)
    await show_confirmation(message, state)

# ---------------- ПОДТВЕРЖДЕНИЕ ----------------

async def show_confirmation(message, state):
    data = await state.get_data()

    text = (
        f"Подтвердите списание:\n\n"
        f"📂 {data['category']}\n"
        f"📦 {data['product']}\n"
        f"🔢 {data['quantity']}\n"
        f"📌 {data['reason']}"
    )

    kb = InlineKeyboardBuilder()
    kb.button(text="✅ Подтвердить", callback_data="confirm")
    kb.button(text="❌ Отмена", callback_data="cancel")

    await message.answer(text, reply_markup=kb.as_markup())
    await state.set_state(WriteOff.confirming)

@dp.callback_query(F.data == "confirm")
async def save_to_db(callback: CallbackQuery, state: FSMContext):
    data = await state.get_data()

    async with aiosqlite.connect("bar.db") as db:
        await db.execute("""
        INSERT INTO writeoffs
        (user_id, username, product, category, quantity, reason, date)
        VALUES (?, ?, ?, ?, ?, ?, ?)
        """, (
            callback.from_user.id,
            callback.from_user.full_name,
            data["product"],
            data["category"],
            data["quantity"],
            data["reason"],
            datetime.now().strftime("%Y-%m-%d")
        ))
        await db.commit()

    await callback.message.answer("✅ Списание сохранено")
    await state.clear()

@dp.callback_query(F.data == "cancel")
async def cancel(callback: CallbackQuery, state: FSMContext):
    await callback.message.answer("❌ Операция отменена")
    await state.clear()

# ---------------- КРАСИВЫЙ ОТЧЕТ ----------------

@dp.message(F.text == "/report")
async def report(message: Message):
    if message.from_user.id not in ADMINS:
        await message.answer("⛔ Нет доступа")
        return

    month = datetime.now().strftime("%Y-%m")

    async with aiosqlite.connect("bar.db") as db:
        cursor = await db.execute("""
        SELECT category, product, reason, SUM(quantity)
        FROM writeoffs
        WHERE date LIKE ?
        GROUP BY category, product, reason
        ORDER BY category, product
        """, (month+"%",))
        rows = await cursor.fetchall()

        cursor_users = await db.execute("""
        SELECT username, SUM(quantity)
        FROM writeoffs
        WHERE date LIKE ?
        GROUP BY username
        """, (month+"%",))
        users_data = await cursor_users.fetchall()

    if not rows:
        await message.answer("За этот месяц списаний нет.")
        return

    report_text = f"📊 ОТЧЕТ ЗА {month}\n"
    report_text += "━━━━━━━━━━━━━━━━━━\n\n"

    categories = {}
    total_month = 0

    for category, product, reason, qty in rows:
        total_month += qty

        categories.setdefault(category, {})
        categories[category].setdefault(product, {})
        categories[category][product][reason] = qty

    for category, products in categories.items():
        report_text += f"📂 {category}\n\n"

        for product, reasons in products.items():
            product_total = sum(reasons.values())
            report_text += f"  📦 {product} — {product_total}\n"

            for reason, qty in reasons.items():
                report_text += f"     ▫ {reason}: {qty}\n"

        report_text += "\n"

    report_text += "━━━━━━━━━━━━━━━━━━\n"
    report_text += f"🧮 ОБЩИЙ ИТОГ: {total_month}\n\n"

    report_text += "👥 ПО СОТРУДНИКАМ:\n"
    for username, qty in users_data:
        report_text += f"   {username} — {qty}\n"

    await message.answer(report_text)

# ---------------- ЗАПУСК ----------------

async def main():
    await init_db()
    await dp.start_polling(bot)

if __name__ == "__main__":

    asyncio.run(main())
