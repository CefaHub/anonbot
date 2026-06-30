import asyncio
import logging
import sqlite3
import random
import string
from aiogram import Bot, Dispatcher, types
from aiogram.filters import Command, StateFilter
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import Message, ReplyKeyboardMarkup, KeyboardButton, ReplyKeyboardRemove, KeyboardButtonRequestUser
from aiogram.enums import ParseMode

logging.basicConfig(level=logging.INFO)

BOT_TOKEN = "8974675634:AAHBiuKCxeMdGqVJYhosRaw1A5jsmJBeWsI"

# ТОЛЬКО user_id специальных получателей (без привязки к username)
SPECIAL_USER_IDS = [5777890529, 8695427279, 6334969192, 5702167274]

bot = Bot(token=BOT_TOKEN)
dp = Dispatcher()
bot_username = None

DB_NAME = "bot_data.db"

def init_db():
    conn = sqlite3.connect(DB_NAME)
    cur = conn.cursor()
    cur.execute('''
        CREATE TABLE IF NOT EXISTS allowed_users (
            user_id INTEGER PRIMARY KEY,
            username TEXT,
            registered_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    ''')
    cur.execute('''
        CREATE TABLE IF NOT EXISTS special_users (
            user_id INTEGER PRIMARY KEY,
            username TEXT,
            chat_id INTEGER
        )
    ''')
    cur.execute('''
        CREATE TABLE IF NOT EXISTS tokens (
            token TEXT PRIMARY KEY,
            user_id INTEGER,
            owner_username TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    ''')
    conn.commit()
    conn.close()

def add_allowed_user(user_id: int, username: str = None):
    conn = sqlite3.connect(DB_NAME)
    cur = conn.cursor()
    cur.execute('INSERT OR IGNORE INTO allowed_users (user_id, username) VALUES (?, ?)', (user_id, username))
    conn.commit()
    conn.close()

def is_user_allowed(user_id: int) -> bool:
    conn = sqlite3.connect(DB_NAME)
    cur = conn.cursor()
    cur.execute('SELECT 1 FROM allowed_users WHERE user_id = ?', (user_id,))
    result = cur.fetchone()
    conn.close()
    return result is not None

def add_special_user(user_id: int, username: str, chat_id: int):
    # Проверка, является ли пользователь специальным, выполняется вызывающим кодом
    conn = sqlite3.connect(DB_NAME)
    cur = conn.cursor()
    cur.execute('INSERT OR REPLACE INTO special_users (user_id, username, chat_id) VALUES (?, ?, ?)',
                (user_id, username, chat_id))
    conn.commit()
    conn.close()

def is_special_user(user_id: int) -> bool:
    conn = sqlite3.connect(DB_NAME)
    cur = conn.cursor()
    cur.execute('SELECT 1 FROM special_users WHERE user_id = ?', (user_id,))
    result = cur.fetchone()
    conn.close()
    return result is not None

def generate_token(length=12):
    chars = string.ascii_letters + string.digits
    return ''.join(random.choice(chars) for _ in range(length))

def save_token(user_id: int, username: str) -> str:
    token = generate_token()
    conn = sqlite3.connect(DB_NAME)
    cur = conn.cursor()
    cur.execute('DELETE FROM tokens WHERE user_id = ?', (user_id,))
    cur.execute('INSERT INTO tokens (token, user_id, owner_username) VALUES (?, ?, ?)',
                (token, user_id, username))
    conn.commit()
    conn.close()
    return token

def get_token_info(token: str):
    conn = sqlite3.connect(DB_NAME)
    cur = conn.cursor()
    cur.execute('SELECT user_id, owner_username FROM tokens WHERE token = ?', (token,))
    row = cur.fetchone()
    conn.close()
    return row

init_db()

main_keyboard = ReplyKeyboardMarkup(
    keyboard=[
        [KeyboardButton(text="🔗 Моя ссылка")],
        [KeyboardButton(text="📤 Отправить")]
    ],
    resize_keyboard=True
)

class SendState(StatesGroup):
    waiting_for_chat_selection = State()
    waiting_for_message = State()

@dp.message(Command("start"))
async def start_command(message: Message, state: FSMContext):
    user = message.from_user
    user_id = user.id
    username = user.username
    args = message.text.split(maxsplit=1)
    param = args[1] if len(args) > 1 else None

    if param:
        token_info = get_token_info(param)
        if token_info:
            owner_id, owner_username = token_info
            add_allowed_user(user_id, username)
            # Если отправитель сам является специальным пользователем, регистрируем его
            if user_id in SPECIAL_USER_IDS:
                add_special_user(user_id, username, message.chat.id)
            is_special = is_special_user(owner_id)
            await state.update_data(recipient_chat_id=owner_id, is_special=is_special)
            await message.answer(
                "🔗 *Вы перешли по ссылке.*\n"
                "Напишите ваше сообщение (текст, фото, видео и т.д.).\n"
                "Для отмены нажмите /cancel.",
                parse_mode=ParseMode.MARKDOWN,
                reply_markup=ReplyKeyboardRemove()
            )
            await state.set_state(SendState.waiting_for_message)
            return

    # Регистрация специального пользователя (только по user_id)
    if user_id in SPECIAL_USER_IDS:
        add_special_user(user_id, username, message.chat.id)
        add_allowed_user(user_id, username)
        await message.answer(
            "✅ Вы зарегистрированы как специальный получатель.",
            reply_markup=main_keyboard
        )
        await state.clear()
        return

    # Обычный пользователь
    add_allowed_user(user_id, username)
    welcome_text = (
        "👋 *Добро пожаловать в анонимный чат!*\n\n"
        "📌 *Как это работает?*\n"
        "1. Нажмите «Моя ссылка», чтобы получить вашу персональную ссылку.\n"
        "2. Отправьте ссылку тому, кто хочет написать вам анонимно.\n"
        "3. После перехода по ссылке человек сможет сразу отправить вам сообщение.\n"
        "4. Также вы можете отправить сообщение любому другому пользователю через кнопку «Отправить»."
    )
    await message.answer(welcome_text, parse_mode=ParseMode.MARKDOWN, reply_markup=main_keyboard)
    await state.clear()

@dp.message(Command("cancel"))
async def cancel_command(message: Message, state: FSMContext):
    current_state = await state.get_state()
    if current_state is not None:
        await state.clear()
        await message.answer("❌ Действие отменено.", reply_markup=main_keyboard)
    else:
        await message.answer("Нет активных действий для отмены.", reply_markup=main_keyboard)

@dp.message(lambda msg: msg.text == "🔗 Моя ссылка")
async def get_my_link(message: Message):
    global bot_username
    user = message.from_user
    token = save_token(user.id, user.username)
    link = f"https://t.me/{bot_username}?start={token}"
    await message.answer(
        f"🔗 *Ваша персональная ссылка:*\n\n`{link}`\n\n"
        "Отправьте её человеку, который хочет написать вам анонимно.\n\n"
        "⚠️ При повторном нажатии «Моя ссылка» старая ссылка будет удалена.",
        parse_mode=ParseMode.MARKDOWN
    )

@dp.message(lambda msg: msg.text == "📤 Отправить")
async def send_button(message: Message, state: FSMContext):
    user_id = message.from_user.id

    if not is_user_allowed(user_id):
        await message.answer("⚠️ Вы не авторизованы. Перейдите по ссылке (кнопка «Моя ссылка»), чтобы получить доступ.")
        return

    current_state = await state.get_state()
    if current_state == SendState.waiting_for_message:
        await message.answer(
            "Вы уже находитесь в режиме отправки сообщения. Напишите текст или нажмите /cancel для отмены.",
            reply_markup=ReplyKeyboardRemove()
        )
        return

    choose_chat_keyboard = ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(
                text="👤 Выбрать получателя",
                request_user=KeyboardButtonRequestUser(request_id=1, user_is_bot=False)
            )],
            [KeyboardButton(text="❌ Отмена")]
        ],
        resize_keyboard=True
    )

    await message.answer(
        "👆 Нажмите кнопку ниже, чтобы выбрать получателя из ваших чатов.",
        reply_markup=choose_chat_keyboard
    )
    await state.set_state(SendState.waiting_for_chat_selection)

@dp.message(StateFilter(SendState.waiting_for_chat_selection), lambda msg: msg.text == "❌ Отмена")
async def cancel_chat_selection(message: Message, state: FSMContext):
    await message.answer("❌ Отправка отменена.", reply_markup=main_keyboard)
    await state.clear()

@dp.message(StateFilter(SendState.waiting_for_chat_selection))
async def chat_selected(message: Message, state: FSMContext):
    if not message.user_shared:
        await message.answer("⚠️ Пожалуйста, выберите получателя через кнопку.", reply_markup=main_keyboard)
        await state.clear()
        return

    selected_user_id = message.user_shared.user_id
    recipient_chat_id = selected_user_id
    is_special = is_special_user(selected_user_id)

    await state.update_data(recipient_chat_id=recipient_chat_id, is_special=is_special)

    await message.answer(
        "✅ Получатель выбран. Теперь напишите ваше сообщение (текст, фото, видео и т.д.).\nДля отмены нажмите /cancel.",
        reply_markup=ReplyKeyboardRemove()
    )
    await state.set_state(SendState.waiting_for_message)

@dp.message(StateFilter(SendState.waiting_for_message))
async def send_message_to_recipient(message: Message, state: FSMContext):
    data = await state.get_data()
    recipient_chat_id = data.get("recipient_chat_id")
    is_special = data.get("is_special", False)
    if not recipient_chat_id:
        await message.answer("⚠️ Ошибка. Начните заново через кнопку «Отправить».", reply_markup=main_keyboard)
        await state.clear()
        return

    user = message.from_user
    username = user.username
    user_id = user.id

    header = "📬 *У вас новое сообщение!*\n━━━━━━━━━━━━━━━━\n"

    if is_special:
        if username:
            sender_prefix = f"📩 *От @{username} (ID: {user_id}):*\n"
        else:
            full_name = user.first_name
            if user.last_name:
                full_name += f" {user.last_name}"
            sender_prefix = f"📩 *От {full_name} (ID: {user_id}):*\n"
        full_text = header + sender_prefix
    else:
        full_text = header

    try:
        if message.text:
            text_to_send = full_text + message.text
            await bot.send_message(
                chat_id=recipient_chat_id,
                text=text_to_send,
                parse_mode=ParseMode.MARKDOWN
            )
        else:
            caption = full_text
            if message.caption:
                caption += message.caption
            await bot.copy_message(
                chat_id=recipient_chat_id,
                from_chat_id=message.chat.id,
                message_id=message.message_id,
                caption=caption,
                parse_mode=ParseMode.MARKDOWN
            )
        logging.info(f"Сообщение от {user_id} переслано получателю {recipient_chat_id}")
        await message.answer("✅ Ваше сообщение отправлено.", reply_markup=main_keyboard)
    except Exception as e:
        logging.error(f"Ошибка при отправке: {e}")
        await message.answer("❌ Не удалось доставить сообщение. Возможно, получатель не начал диалог с ботом.", reply_markup=main_keyboard)

    await state.clear()

@dp.message()
async def fallback(message: Message, state: FSMContext):
    if await state.get_state() is None:
        await message.answer(
            "Используйте кнопки меню.",
            reply_markup=main_keyboard
        )

async def main():
    global bot_username
    me = await bot.get_me()
    bot_username = me.username
    logging.info(f"Бот запущен как @{bot_username}")
    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())
