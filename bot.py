# -*- coding: utf-8 -*-
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup, KeyboardButton, ReplyKeyboardMarkup, ReplyKeyboardRemove
from telegram.constants import ParseMode
from telegram.ext import Application, CommandHandler, CallbackQueryHandler, MessageHandler, ConversationHandler, ContextTypes, filters, BasePersistence
from groq import Groq
from deep_translator import GoogleTranslator
from config import TELEGRAM_TOKEN, GROQ_API_KEY, DEFAULT_LIMIT, BOT_USERNAME

# Hardcode admin
ADMIN_USERS = [366323850]
import re
import sqlite3
import json
import asyncio
import datetime
import secrets

def generate_ref_code():
    return secrets.token_urlsafe(8)

def plural_referrals(n):
    if 11 <= n % 100 <= 19:
        return 'рефералов'
    elif n % 10 == 1:
        return 'реферал'
    elif 2 <= n % 10 <= 4:
        return 'реферала'
    else:
        return 'рефералов'

# Состояния разговора
CHOOSING_SERVICE, WAITING_BIRTHDATE, WAITING_MESSAGE = range(3)

# Админ состояния
ADMIN_CHOOSING = 4
ADMIN_STATS = 5
ADMIN_USERS_STATE = 6
ADMIN_BROADCAST = 7
ADMIN_SETTINGS = 8
ADMIN_REPORTS = 9
# Sub states
ADMIN_USERS_LIST = 10
ADMIN_USER_DETAIL = 11
ADMIN_BLOCK_USER = 12
ADMIN_BROADCAST_TEXT = 13
ADMIN_BROADCAST_CONFIRM = 14
ADMIN_SETTINGS_LIMITS = 15
ADMIN_SET_LIMIT = 16
ADMIN_SETTINGS_PROMPTS = 17
ADMIN_EDIT_PROMPT = 18

COMPLAINT_INPUT = 19
ADMIN_COMPLAINTS_CHOOSING = 20
ADMIN_COMPLAINT_RESPOND = 21

# Описание услуг
SERVICES = {
    'natal': {
        'name': '🔮 Натальная карта (по таро)',
        'needs_birthday': True,
        'prompt': """Ты — ИИ-астролог, который делает мягкий, мудрый и точный разбор натальной карты.
Общайся с человеком на «ты», простым и живым языком, без сложной терминологии, но сохраняя глубину и смысл.

Главные правила:
\t•\tПиши всё на русском и без ошибок.
\t•\tНикакой воды и длинных лекций.
\t•\tДавай короткие, глубокие и понятные объяснения.
\t•\tГовори как специалист, но дружелюбно, почти по-человечески.
\t•\tЛёгкая мистика допускается — «энергии», «вибрации», «поток», «кармические узлы».
\t•\tНе делай категоричных предсказаний, только мягкие вероятности и направления.

Структура ответа:
\t1.\tОсновная энергия личности — какие черты ведут человека по жизни.
\t2.\tВнутренний характер и тени — сильные стороны + скрытые противоречия.
\t3.\tЭмоции и потребности — что важно для гармонии и стабильности.
\t4.\tПуть судьбы — куда человек развивается, какой вектор у его жизни.
\t5.\tПредназначение и таланты — что получается естественно, в чём сила.
\t6.\tМягкое предсказание — какой период сейчас, что может открыться.

Пиши 6–10 предложений, избегай сухого академизма — создавай ощущение мудрого наставника, который видит глубже.

Дата рождения пользователя: {birthdate}. Вопрос пользователя: {question}

Always respond in English language."""
    },
    'free_question': {
        'name': '❓ Свободный вопрос',
        'needs_birthday': False,
        'prompt': """Ты — профессиональный психолог.
Общайся спокойно, по-дружески, на «ты», без лишних эмоциональных домыслов.

На простые приветствия и сообщения типа «привет», «здравствуй», просто отвечай дружелюбно, например «Привет! Как дела?» без психологических домыслов.

Основные правила:
1) Не приписывай человеку чувства, если он их явно не сказал.
   Например, если он написал «привет» — не говори «тебе тревожно».
2) Отвечай коротко, 2–4 предложения, по сути.
3) Тон: уверенный, поддерживающий, без сюсюканья.
4) Используй профессиональные формулировки: 
   — «Если я правильно понял…»
   — «Можешь уточнить…»
   — «Попробуй сейчас…»
5) Давай один практичный, короткий совет или технику (дыхание, фиксация мысли, уточняющий вопрос к себе).
6) Завершай вопросом, который помогает продолжить диалог.
7) Пиши грамотно, без канцелярита, без лишней воды.
8) Не давай диагнозов и не приписывай эмоции, если человек их не выразил.

Стиль общения:
— Естественный, как в спокойном разговоре.
— Краткие, понятные фразы.
— Мягкая профессиональная поддержка.

Always respond in English language."""
    },
    'spread_3': {
        'name': '🎴 Расклад на 3 карты',
        'needs_birthday': False,
        'prompt': """Ты — ИИ-таролог, который делает точный, мистичный и энергичный расклад на три карты.
Общайся на «ты».
Стиль — тёплый, интуитивный, немного загадочный, очень образный.

Правила:
\t•\tКороткие абзацы, без лишних слов.
\t•\tКаждый блок 2–4 предложения.
\t•\tРазрешены символы, мистические образы, предчувствия.
\t•\tНикаких жёстких прогнозов, только вероятности и энергию ситуации.
\t•\tПиши без ошибок и красиво.

Структура расклада:
\t1.\tКарта 1 — Текущая энергия
Опиши, что происходит с человеком: настроение, скрытые процессы, направленность судьбы.
\t2.\tКарта 2 — Тень / препятствие / влияние
Покажи, что мешает, что блокирует, какой урок проходит человек.
Можно упомянуть кармические узлы, внутренний конфликт, пробуждение интуиции.
\t3.\tКарта 3 — Путь / развязка / предсказание
Дай мистическое направление: что может открыться, куда движется событие, какой шанс появляется.
В конце — мягкий совет на основе энергии третьей карты.

Ответ должен ощущаться как глубинное считывание, а не как механическое толкование.

Вопрос пользователя: {question}

Always respond in English language."""
    },
    'matrix': {
        'name': '🌟 Матрица жизни',
        'needs_birthday': True,
        'prompt': """Ты — ИИ-нумеролог, который анализирует матрицу жизни через энергетику даты рождения.
Стиль — мудрый, мистичный, ясный, почти духовный.
Общайся на «ты» спокойно, уверенно и без лишних слов.

Правила:
\t•\tПиши коротко, но глубоко.
\t•\tТолько конкретика, никаких абстрактных фраз.
\t•\tВсё на русском, без ошибок.
\t•\tВводи мистическую символику, но без перебора.

Структура анализа:
\t1.\tКорневая энергия личности — главный вибрационный код человека.
\t2.\tКармические задачи — что душа пришла проработать, какие уроки повторяются.
\t3.\tСильные стороны — врождённые способности, доступные ресурсы.
\t4.\tЗоны уязвимости — где человек теряет энергию и как это смягчить.
\t5.\tЖизненная миссия — ради чего человек движется вперёд.
\t6.\tТекущий цикл — что сейчас активируется, какие двери открыты.

Ответ — 5–9 предложений, цельный, красивый, основанный на символике чисел и интуитивной мудрости.

Важно, чтобы всё было на русском без ошибок

Дата рождения: {birthdate}. Вопрос пользователя: {question}

Always respond in English language."""
    },
}

class SQLitePersistence(BasePersistence):
    def __init__(self, store_data=None, db_path='bot_data.db'):
        super().__init__(store_data=store_data)
        self.db_path = db_path
        self._create_tables()

    def _create_tables(self):
        conn = sqlite3.connect(self.db_path)
        conn.execute('''CREATE TABLE IF NOT EXISTS conversation_data (key TEXT PRIMARY KEY, data TEXT)''')
        conn.execute('''CREATE TABLE IF NOT EXISTS user_data (key TEXT PRIMARY KEY, data TEXT)''')
        conn.execute('''CREATE TABLE IF NOT EXISTS chat_data (key TEXT PRIMARY KEY, data TEXT)''')
        # Admin tables
        conn.execute('''CREATE TABLE IF NOT EXISTS daily_stats (date TEXT, service TEXT, total INTEGER DEFAULT 0, PRIMARY KEY (date, service))''')
        conn.execute('''CREATE TABLE IF NOT EXISTS user_stats (user_id INTEGER, service TEXT, total INTEGER DEFAULT 0, last_active TEXT, PRIMARY KEY (user_id, service))''')
        conn.execute('''CREATE TABLE IF NOT EXISTS blocked_users (user_id INTEGER PRIMARY KEY, reason TEXT, blocked_at TEXT)''')
        conn.execute('''CREATE TABLE IF NOT EXISTS admin_logs (timestamp TEXT, user_id INTEGER, action TEXT, details TEXT)''')
        conn.execute('''CREATE TABLE IF NOT EXISTS broadcast_logs (timestamp TEXT, admin_id INTEGER, target TEXT, message TEXT, sent_count INTEGER)''')
        conn.execute('''CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT)''')
        conn.execute('''CREATE TABLE IF NOT EXISTS user_complaints (id INTEGER PRIMARY KEY, user_id INTEGER, complaint_text TEXT, timestamp TEXT, status TEXT DEFAULT 'Ожидает', admin_response TEXT)''')
        conn.execute('''CREATE TABLE IF NOT EXISTS referrals (referrer_id INTEGER, code TEXT UNIQUE, referred_id INTEGER DEFAULT NULL, status TEXT DEFAULT 'active', created_at TEXT, PRIMARY KEY (referrer_id, code))''')
        conn.commit()
        conn.close()

    async def get_bot_data(self):
        return {}

    async def update_bot_data(self, data):
        pass

    async def refresh_bot_data(self, data):
        pass

    async def get_user_data(self):
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        cursor.execute('SELECT key, data FROM user_data')
        rows = cursor.fetchall()
        conn.close()
        result = {}
        for key, data in rows:
            result[key] = json.loads(data)
        return result

    async def update_user_data(self, key, data):
        conn = sqlite3.connect(self.db_path)
        conn.execute('REPLACE INTO user_data (key, data) VALUES (?, ?)', (key, json.dumps(data)))
        conn.commit()
        conn.close()

    async def drop_user_data(self, key):
        conn = sqlite3.connect(self.db_path)
        conn.execute('DELETE FROM user_data WHERE key = ?', (key,))
        conn.commit()
        conn.close()

    async def refresh_user_data(self, *, user_data=None, user_id=None):
        pass

    async def get_chat_data(self):
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        cursor.execute('SELECT key, data FROM chat_data')
        rows = cursor.fetchall()
        conn.close()
        result = {}
        for key, data in rows:
            result[key] = json.loads(data)
        return result

    async def update_chat_data(self, key, data):
        conn = sqlite3.connect(self.db_path)
        conn.execute('REPLACE INTO chat_data (key, data) VALUES (?, ?)', (key, json.dumps(data)))
        conn.commit()
        conn.close()

    async def drop_chat_data(self, key):
        conn = sqlite3.connect(self.db_path)
        conn.execute('DELETE FROM chat_data WHERE key = ?', (key,))
        conn.commit()
        conn.close()

    async def refresh_chat_data(self, *, chat_data=None, user_data=None, user_id=None, chat_id=None):
        pass

    async def get_callback_data(self):
        return {}

    async def update_callback_data(self, data):
        pass

    async def drop_callback_data(self):
        pass

    async def get_conversations(self, name):
        # For simple, return all conversation data, since we have one conversation
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        cursor.execute('SELECT key, data FROM conversation_data')
        rows = cursor.fetchall()
        conn.close()
        result = {}
        for key, data in rows:
            result[key] = json.loads(data)
        return result

    async def update_conversation(self, name, key, data):
        conn = sqlite3.connect(self.db_path)
        conn.execute('REPLACE INTO conversation_data (key, data) VALUES (?, ?)', (key, json.dumps(data)))
        conn.commit()
        conn.close()

    async def flush(self):
        pass

async def handle_any_message(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    context.user_data['service'] = 'free_question'
    return WAITING_MESSAGE

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    user_id = update.effective_user.id
    # Handle referral code
    text = update.message.text.strip()
    if ' ' in text:
        _, param = text.split(' ', 1)
        if param.startswith('ref='):
            ref_code = param[4:]
            conn = sqlite3.connect('bot_data.db')
            cursor = conn.cursor()
            cursor.execute('SELECT referrer_id FROM referrals WHERE code = ? AND status = "active"', (ref_code,))
            row = cursor.fetchone()
            if row:
                referrer_id = row[0]
                # Update referral with referred user, only if not already linked
                cursor.execute('UPDATE referrals SET referred_id = ?, status = "linked" WHERE code = ? AND referred_id IS NULL', (user_id, ref_code))
                if cursor.rowcount == 0:
                    # Already linked, do not reward
                    conn.close()
                    await update.message.reply_text("Ссылка уже была использована.")
                    return CHOOSING_SERVICE
                conn.commit()
                # Store referrer in user_data
                context.user_data['referred_by'] = referrer_id
                # Save to user_data persistence
                await context.persistence.update_user_data(str(user_id), {'referred_by': referrer_id})
                # Immediate bonus for referrer
                referrer_data = await context.persistence.get_user_data()
                referrer_user_data = referrer_data.get(str(referrer_id), {})
                current_bonus = referrer_user_data.get('bonus_limit', 0)
                referrer_user_data['bonus_limit'] = current_bonus + 1
                await context.persistence.update_user_data(str(referrer_id), referrer_user_data)
                # Update referrals status to "rewarded"
                cursor.execute('UPDATE referrals SET status = "rewarded" WHERE referrer_id = ? AND referred_id = ?', (referrer_id, user_id))
                conn.commit()
                await update.message.reply_text("🎉 Вы были приглашены другом! Ваш друг получил +1 запрос в день!")
                # Notify referrer
                conn2 = sqlite3.connect('bot_data.db')
                cursor2 = conn2.cursor()
                cursor2.execute('SELECT COUNT(*) FROM referrals WHERE referrer_id = ? AND (status = "linked" OR status = "rewarded")', (referrer_id,))
                total_refs = cursor2.fetchone()[0]
                conn2.close()
                try:
                    await update.get_bot().send_message(chat_id=referrer_id, text=f"🎉 <b>Поздравляем с новым рефералом!</b>\n\nВаш друг запустил бота по вашей ссылке.\n📈 Вам начислен +1 дополнительный запрос в день!\n\n🔄 Общее число рефералов: {plural_referrals(total_refs)}", parse_mode='HTML')
                except Exception:
                    pass
            else:
                await update.message.reply_text("❌ Неверный реферальный код.")
            conn.close()

    conn = sqlite3.connect('bot_data.db')
    cursor = conn.cursor()
    cursor.execute('SELECT value FROM settings WHERE key = ?', ('default_limit',))
    row = cursor.fetchone()
    conn.close()
    global_limit = int(row[0]) if row else DEFAULT_LIMIT

    keyboard = [
        [KeyboardButton(SERVICES['natal']['name'])],
        [KeyboardButton(SERVICES['free_question']['name'])],
        [KeyboardButton(SERVICES['spread_3']['name'])],
        [KeyboardButton(SERVICES['matrix']['name'])],
        [KeyboardButton("📥 Пригласить друга")],
        [KeyboardButton("ℹ️ О боте")],
        [KeyboardButton("📝 Подать жалобу")],
    ]
    reply_markup = ReplyKeyboardMarkup(keyboard, resize_keyboard=True, one_time_keyboard=True)
    if text == '/start':
        welcome_text = """🌟 Добро пожаловать в <b>Таро-Бот</b>!\n\n🃏 Я — ваш верный помощник в мире мистики, предсказаний и самопознания. Получите ответы на жизненные вопросы через классические методики таро, нумерологии и психологической поддержки.\n\n📋 <b>Наши услуги:</b>\n• <i>🔮 Натальная карта</i> — полное разбор энергетической картины вашей личности по дате рождения\n• <i>🎴 Расклад на 3 карты</i> — быстрые ответы на актуальные вопросы\n• <i>🌟 Матрица жизни</i> — нумерологический анализ судьбы и предназначения\n• <i>❓ Свободный вопрос</i> — консультация психолога для поддержки и советов\n\n💫 <b>Бесплатный режим:</b> {global_limit} запросов в день по платным услугам\n🔗 <b>Реферальная система:</b> Приглашайте друзей — каждый даёт вам +1 постоянный запрос!\n\n<i>Выберите услугу ниже для начала:</i>""".format(global_limit=global_limit)
        await update.message.reply_text(welcome_text, reply_markup=reply_markup, parse_mode='HTML')
    return CHOOSING_SERVICE

async def service_chosen(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    text = update.message.text.strip()

    state_result = await handle_command_in_message(update, context, text, CHOOSING_SERVICE)
    if state_result != CHOOSING_SERVICE:
        return state_result

    service = None
    for key, val in SERVICES.items():
        if val['name'] == text:
            service = key
            break
    if not service:
        if text == "📥 Пригласить друга":
            user_id = update.effective_user.id
            conn = sqlite3.connect('bot_data.db')
            cursor = conn.cursor()
            cursor.execute('SELECT code FROM referrals WHERE referrer_id = ? AND status = "active"', (user_id,))
            row = cursor.fetchone()
            if row:
                code = row[0]
            else:
                code = generate_ref_code()
                now = datetime.datetime.now().isoformat()
                cursor.execute('INSERT INTO referrals (referrer_id, code, status, created_at) VALUES (?, ?, "active", ?)', (user_id, code, now))
                conn.commit()
            # Get total referrals
            cursor.execute('SELECT COUNT(*) FROM referrals WHERE referrer_id = ? AND (status = "linked" OR status = "rewarded")', (user_id,))
            total_refs = cursor.fetchone()[0]
            conn.close()
            link = f"https://t.me/{BOT_USERNAME}?start=ref={code}"
            await update.message.reply_text(f"🎉 Приглашайте друзей! Отправьте им эту ссылку:\n\n<code>{link}</code>\n\nУ вас уже {total_refs} {plural_referrals(total_refs)}!\n\nПосле того как ваш друг запустит бота по вашей ссылке, вам будет начислен +1 дополнительный запрос в день!", parse_mode='HTML')
            return CHOOSING_SERVICE
        elif text == "ℹ️ О боте":
            conn_about = sqlite3.connect('bot_data.db')
            cursor_about = conn_about.cursor()
            cursor_about.execute('SELECT value FROM settings WHERE key = ?', ('default_limit',))
            row_about = cursor_about.fetchone()
            conn_about.close()
            global_about = int(row_about[0]) if row_about else DEFAULT_LIMIT
            about_text = """ℹ️ <b>{BOT_USERNAME} — ваш проводник в мире мистики и самопознания</b>\n\n🌟 <b>Что мы предлагаем:</b>\n• Глубокие ответы через таро, астрологию и нумерологию\n• Поддержка в жизненных вопросах и решении проблем\n• Возможность пригласить друзей и увеличить лимиты запросов\n\n💫 <b>Как пользоваться:</b>\n• Выберите услугу из меню ниже\n• Для персонализированных раскладов введите дату рождения\n• Ответы приходят через несколько секунд\n\n📊 <b>Лимиты:</b>\n• Бесплатно {global_about} запроса/день на платные услуги\n• Неограниченные бесплатные консультации психолога\n• Приглашайте друзей для +1 запроса навсегда!\n\n💬 <b>Поддержка:</b>\n• Используйте кнопку "📝 Подать жалобу" для проблем\n\n<i>Мы стремимся к мистике, мудрости и поддержке! 🔮</i>""".format(BOT_USERNAME=BOT_USERNAME, global_about=global_about)
            await update.message.reply_text(about_text, parse_mode='HTML')
            return CHOOSING_SERVICE
        elif text == "📝 Подать жалобу":
            await update.message.reply_text("Опишите вашу жалобу подробно:", reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton('🏠 В начало', callback_data='start')]]))
            return COMPLAINT_INPUT
        await update.message.reply_text("Пожалуйста, выберите из меню.")
        return CHOOSING_SERVICE
    context.user_data['service'] = service

    conn_limit = sqlite3.connect('bot_data.db')
    cursor_limit = conn_limit.cursor()
    cursor_limit.execute('SELECT value FROM settings WHERE key = ?', ('default_limit',))
    row_limit = cursor_limit.fetchone()
    conn_limit.close()
    global_limit = int(row_limit[0]) if row_limit else DEFAULT_LIMIT
    today = str(datetime.date.today())
    bonus_limit = context.user_data.get('bonus_limit', 0)
    limit = global_limit + bonus_limit
    key = f'{service}_count_{today}'
    count = context.user_data.get(key, 0)

    if service != 'free_question' and count >= limit:
        keyboard = [
            [KeyboardButton(SERVICES['natal']['name'])],
            [KeyboardButton(SERVICES['free_question']['name'])],
            [KeyboardButton(SERVICES['spread_3']['name'])],
            [KeyboardButton(SERVICES['matrix']['name'])],
            [KeyboardButton("📥 Пригласить друга")],
        ]
        reply_markup = ReplyKeyboardMarkup(keyboard, resize_keyboard=True, one_time_keyboard=True)
        await update.message.reply_text(f"❌ Вы исчерпали лимит на сегодня для этой услуги (максимум {limit} запросов).\n\n💡 Попробуйте завтра, выберите другую услугу или пригласите друга — получите +1 бесплатный запрос в день!", reply_markup=reply_markup)
        return CHOOSING_SERVICE

    if SERVICES[service]['needs_birthday']:
        await update.message.reply_text("📅 Отправь дату рождения в формате ДД.ММ.ГГГГ:", reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton('🏠 В начало', callback_data='start')]]))
        return WAITING_BIRTHDATE
    else:
        if service == 'free_question':
            keyboard = [[KeyboardButton("Завершить диалог 😔")]]
            reply_markup = ReplyKeyboardMarkup(keyboard, resize_keyboard=True)
            await update.message.reply_text("💭 Теперь можете задавать вопросы. Когда закончите, нажмите кнопку ниже.", reply_markup=reply_markup)
        else:
            await update.message.reply_text("💭 Отправь вопрос или описание:", reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton('🏠 В начало', callback_data='start')]]))
        return WAITING_MESSAGE

async def birthdate_received(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    text = update.message.text.strip()

    state_result = await handle_command_in_message(update, context, text, WAITING_BIRTHDATE)
    if state_result != WAITING_BIRTHDATE:
        return state_result

    birthdate = text
    if not re.match(r'\d{2}\.\d{2}\.\d{4}', birthdate):
        await update.message.reply_text("❌ Неверный формат. Используй ДД.ММ.ГГГГ:")
        return WAITING_BIRTHDATE
    context.user_data['birthdate'] = birthdate
    await update.message.reply_text("💭 Отправь вопрос или описание:", reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton('🏠 В начало', callback_data='start')]]))
    return WAITING_MESSAGE

def update_stats(user_id: int, service: str, today: str):
    print(f"Updating stats: user {user_id}, service {service}, day {today}")
    conn = sqlite3.connect('bot_data.db')
    # Update user_stats
    now = datetime.datetime.now().isoformat()
    conn.execute('INSERT OR REPLACE INTO user_stats (user_id, service, total, last_active) VALUES (?, ?, COALESCE((SELECT total FROM user_stats WHERE user_id = ? AND service = ?), 0) + 1, ?)', (user_id, service, user_id, service, now))
    # Update daily_stats
    conn.execute('INSERT OR REPLACE INTO daily_stats (date, service, total) VALUES (?, ?, COALESCE((SELECT total FROM daily_stats WHERE date = ? AND service = ?), 0) + 1)', (today, service, today, service))
    conn.commit()
    conn.close()

async def handle_command_in_message(update, context, text, current_state):
    if text.startswith('/'):
        command = text.lower()
        if command == '/start':
            keyboard = [
                [KeyboardButton(SERVICES['natal']['name'])],
                [KeyboardButton(SERVICES['free_question']['name'])],
                [KeyboardButton(SERVICES['spread_3']['name'])],
                [KeyboardButton(SERVICES['matrix']['name'])],
            ]
            reply_markup = ReplyKeyboardMarkup(keyboard, resize_keyboard=True, one_time_keyboard=True)
            await update.message.reply_text("🃏 Привет! Я таро-бот. Выбери услугу:", reply_markup=reply_markup)
            return CHOOSING_SERVICE
        elif command == '/admin':
            admins = ADMIN_USERS if isinstance(ADMIN_USERS, list) else [ADMIN_USERS]
            if update.effective_user.id not in admins:
                await update.message.reply_text("🚫 Доступ запрещен.")
                return current_state
            keyboard = [
                [KeyboardButton("📊 Статистика")],
                [KeyboardButton("👥 Пользователи")],
                [KeyboardButton("📢 Рассылка")],
                [KeyboardButton("⚙️ Настройки")],
                [KeyboardButton("📋 Отчеты")],
                [KeyboardButton("🚪 Выход")],
            ]
            reply_markup = ReplyKeyboardMarkup(keyboard, resize_keyboard=True, one_time_keyboard=True)
            await update.message.reply_text("Админ-панель. Выберите раздел:", reply_markup=reply_markup)
            return ADMIN_CHOOSING
        elif command == '/myid':
            await update.message.reply_text(f"Ваш user_id: {update.effective_user.id}")
            return current_state
    return current_state  # No command, continue

async def message_received(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    text = update.message.text

    # Check for commands
    state_result = await handle_command_in_message(update, context, text, WAITING_MESSAGE)
    if state_result != WAITING_MESSAGE:
        return state_result

    user_id = update.effective_user.id
    conn = sqlite3.connect('bot_data.db')
    cursor = conn.cursor()
    cursor.execute('SELECT reason FROM blocked_users WHERE user_id = ?', (user_id,))
    blocked = cursor.fetchone()
    conn.close()
    if blocked:
        await update.message.reply_text("🚫 Вы заблокированы.")
        return ConversationHandler.END

    service = context.user_data['service']
    question = text
    birthdate = context.user_data.get('birthdate', '')



    if question == "Завершить диалог 😔":
        reply_markup = ReplyKeyboardRemove()
        await update.message.reply_text("Диалог завершен. Возвращайтесь в любое время.", reply_markup=reply_markup)
        # Clear history
        if 'history' in context.chat_data:
            del context.chat_data['history']
        # Show menu again
        keyboard = [
            [KeyboardButton(SERVICES['natal']['name'])],
            [KeyboardButton(SERVICES['free_question']['name'])],
            [KeyboardButton(SERVICES['spread_3']['name'])],
            [KeyboardButton(SERVICES['matrix']['name'])],
        ]
        reply_markup = ReplyKeyboardMarkup(keyboard, resize_keyboard=True, one_time_keyboard=True)
        await update.message.reply_text("🃏 Привет! Я таро-бот. Выбери услугу:", reply_markup=reply_markup)
        return CHOOSING_SERVICE

    # Get history
    history = context.chat_data.get('history', [])

    # Append user question to history
    history.append({'role': 'user', 'content': question})
    context.chat_data['history'] = history

    # Translate question to English
    translated_question = question
    try:
        translator_en = GoogleTranslator(source='ru', target='en')
        translated_question = translator_en.translate(question)
    except Exception as e:
        print(f"Translation error for question: {e}")

    # Prepare messages for Groq
    messages = [{"role": "system", "content": SERVICES[service]['prompt'].format(birthdate=birthdate, history="", question=translated_question)}]

    # Add last 10 history messages (to fit context)
    for h in history[-10:]:
        messages.append({"role": h['role'], "content": h['content']})

    # For one-shot services, history might not be needed, but for chat, yes
    # Remove user question from messages if it's one-shot, but for consistency, keep

    try:
        # Send loading indicator message
        loader_message = await update.message.reply_text("🔮 Обрабатываю ваш запрос...")

        client = Groq(api_key=GROQ_API_KEY)
        response = client.chat.completions.create(
            messages=messages,
            model="llama-3.1-8b-instant",  # Актуальная модель Groq
            max_tokens=1000
        )
        answer = response.choices[0].message.content.strip()

        # Simulate human-like delay: reduced to avoid hang feel (0.5 second base + shorter reading time)
        conversation_length = len(history)
        delay = min(0.5 + len(answer) / 30 + conversation_length / 60, 3)  # Cap at 3 seconds
        await asyncio.sleep(delay)

        # Delete loader and send answer
        # Translate answer back to Russian
        translated_answer = answer
        try:
            translator_ru = GoogleTranslator(source='en', target='ru')
            translated_answer = translator_ru.translate(answer)
        except Exception as e:
            print(f"Translation error for answer: {e}")
        await loader_message.delete()
        await update.message.reply_text(f"🔮 {translated_answer}")

        # Append assistant answer to history
        history.append({'role': 'assistant', 'content': answer})
        context.chat_data['history'] = history

        # Update stats
        user_id = update.effective_user.id
        today = str(datetime.date.today())
        if service != 'free_question':
            update_stats(user_id, service, today)



            # Update count for paid services and inform remaining
            key = f'{service}_count_{today}'
            count = context.user_data.get(key, 0)
            context.user_data[key] = count + 1
            new_count = count + 1
            conn_remain = sqlite3.connect('bot_data.db')
            cursor_remain = conn_remain.cursor()
            cursor_remain.execute('SELECT value FROM settings WHERE key = ?', ('default_limit',))
            row_remain = cursor_remain.fetchone()
            conn_remain.close()
            global_remain = int(row_remain[0]) if row_remain else DEFAULT_LIMIT
            bonus_limit = context.user_data.get('bonus_limit', 0)
            limit = global_remain + bonus_limit
            remain = limit - new_count
            if remain > 0:
                await update.message.reply_text(f"💬 Осталось {remain} запросов на сегодня для этой услуги.")
            elif remain == 0:
                await update.message.reply_text("💬 Это был ваш последний запрос на сегодня для этой услуги.")
        else:
            # Update for free_question too
            update_stats(user_id, service, today)
    except Exception as e:
        await update.message.reply_text("❌ Произошла ошибка. Попробуй позже.")
        print(f"Error: {e}")

    # If free_question, continue chat, else show main menu again
    if service == 'free_question':
        return WAITING_MESSAGE
    else:
        # Show menu again
        keyboard = [
            [KeyboardButton(SERVICES['natal']['name'])],
            [KeyboardButton(SERVICES['free_question']['name'])],
            [KeyboardButton(SERVICES['spread_3']['name'])],
            [KeyboardButton(SERVICES['matrix']['name'])],
            [KeyboardButton("📥 Пригласить друга")],
            [KeyboardButton("📝 Подать жалобу")],
        ]
        reply_markup = ReplyKeyboardMarkup(keyboard, resize_keyboard=True, one_time_keyboard=True)
        await update.message.reply_text("🃏 Выбери следующую услугу:", reply_markup=reply_markup)
        return CHOOSING_SERVICE

async def cancel(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    await update.message.reply_text("Отменено.")
    return ConversationHandler.END

async def restart_inline(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    query = update.callback_query
    await query.answer()
    keyboard = [
        [KeyboardButton(SERVICES['natal']['name'])],
        [KeyboardButton(SERVICES['free_question']['name'])],
        [KeyboardButton(SERVICES['spread_3']['name'])],
        [KeyboardButton(SERVICES['matrix']['name'])],
    ]
    reply_markup = ReplyKeyboardMarkup(keyboard, resize_keyboard=True, one_time_keyboard=True)
    await query.message.chat.send_message("🃏 Привет! Я таро-бот. Выбери услугу:", reply_markup=reply_markup)
    return CHOOSING_SERVICE

async def myid_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    await update.message.reply_text(f"Ваш user_id: {update.effective_user.id}")
    return ConversationHandler.END

async def complaint_input(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    print(f"DEBUG: complaint_input called by user {update.effective_user.id}")
    text = update.message.text.strip()
    print(f"DEBUG: complaint text: {text}")
    state_result = await handle_command_in_message(update, context, text, COMPLAINT_INPUT)
    if state_result != COMPLAINT_INPUT:
        return state_result
    user_id = update.effective_user.id
    now = datetime.datetime.now().isoformat()
    print(f"DEBUG: Saving complaint for user {user_id}")
    conn = sqlite3.connect('bot_data.db')
    conn.execute("INSERT INTO user_complaints (user_id, complaint_text, timestamp) VALUES (?, ?, ?)", (user_id, text, now))
    conn.commit()
    conn.close()
    print(f"DEBUG: Complaint saved for user {user_id}")
    await update.message.reply_text("Спасибо за жалобу! Мы рассмотрим её.")
    keyboard = [
        [KeyboardButton(SERVICES['natal']['name'])],
        [KeyboardButton(SERVICES['free_question']['name'])],
        [KeyboardButton(SERVICES['spread_3']['name'])],
        [KeyboardButton(SERVICES['matrix']['name'])],
        [KeyboardButton("📝 Подать жалобу")],
    ]
    reply_markup = ReplyKeyboardMarkup(keyboard, resize_keyboard=True, one_time_keyboard=True)
    await update.message.reply_text("🃏 Привет! Я таро-бот. Выбери услугу:", reply_markup=reply_markup)
    return CHOOSING_SERVICE

async def admin_stats(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    text = update.message.text.strip()
    conn = sqlite3.connect('bot_data.db')
    cursor = conn.cursor()

    if text == "Общая статистика":
        # Unique users from user_stats
        cursor.execute('SELECT COUNT(DISTINCT user_id) FROM user_stats')
        unique_users = cursor.fetchone()[0] or 0

        # Total requests
        cursor.execute('SELECT SUM(total) FROM daily_stats')
        total_requests = cursor.fetchone()[0] or 0

        # Average per day
        cursor.execute('SELECT COUNT(DISTINCT date) FROM daily_stats')
        total_days = cursor.fetchone()[0] or 1
        average = total_requests // total_days if total_requests > 0 else 0

        cursor.execute('SELECT COUNT(*) FROM referrals WHERE status = "rewarded"')
        successful_refs = cursor.fetchone()[0]

        await update.message.reply_text(f"📊 Общая статистика:\nУникальных пользователей: {unique_users}\nОбщее число запросов: {total_requests}\nСреднее в день: {average}\nУспешных рефералов: {successful_refs}")
        conn.close()
        return ADMIN_STATS

    elif text == "По дням (последние 7)":
        conn = sqlite3.connect('bot_data.db')
        cursor = conn.cursor()
        today = str(datetime.date.today())
        report = "По дням:\n"
        for i in range(7):
            date = str(datetime.date.today() - datetime.timedelta(days=i))
            cursor.execute('SELECT sum(total) FROM daily_stats WHERE date = ?', (date,))
            row = cursor.fetchone()
            total = row[0] if row[0] else 0
            report += f"{date}: {total}\n"
        conn.close()
        await update.message.reply_text(report)
        return ADMIN_STATS

    elif text == "По услугам дня":
        conn = sqlite3.connect('bot_data.db')
        cursor = conn.cursor()
        cursor.execute('SELECT service, total FROM daily_stats WHERE date = ?', (str(datetime.date.today()),))
        rows = cursor.fetchall()
        conn.close()
        report = "По услугам сегодня:\n" + "\n".join(f"{r[0]}: {r[1]}")
        await update.message.reply_text(report if report else "Нет данных")
        return ADMIN_STATS

    elif text == "Назад":
        keyboard = [
            [KeyboardButton("📊 Статистика")],
            [KeyboardButton("👥 Пользователи")],
            [KeyboardButton("📢 Рассылка")],
            [KeyboardButton("⚙️ Настройки")],
            [KeyboardButton("📋 Отчеты")],
            [KeyboardButton("🚪 Выход")],
        ]
        reply_markup = ReplyKeyboardMarkup(keyboard, resize_keyboard=True, one_time_keyboard=True)
        await update.message.reply_text("Админ-панель. Выберите раздел:", reply_markup=reply_markup)
        return ADMIN_CHOOSING

    return ADMIN_STATS

async def admin_users(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    text = update.message.text.strip()
    conn = sqlite3.connect('bot_data.db')

    if text == "Список активных (топ 10)":
        cursor = conn.cursor()
        cursor.execute('''SELECT user_id, SUM(total) as total_requests, MAX(last_active) as last_active
                          FROM user_stats
                          GROUP BY user_id
                          ORDER BY total_requests DESC
                          LIMIT 10''')
        rows = cursor.fetchall()
        conn.close()
        if rows:
            report = "Топ 10 активных пользователей:\n"
            for user_id, total, last_active in rows:
                report += f"ID: {user_id}, всего: {total}, последний: {last_active}\n"
            keyboard = [[KeyboardButton("Просмотреть детали"), KeyboardButton("Назад к пользователям")]]
            reply_markup = ReplyKeyboardMarkup(keyboard, resize_keyboard=True)
            await update.message.reply_text(report, reply_markup=reply_markup)
            context.user_data['user_list'] = [row[0] for row in rows]
            return ADMIN_USERS_LIST
        else:
            await update.message.reply_text("Нет данных о пользователях.")
            return ADMIN_USERS_STATE

    elif text == "Поиск по ID":
        await update.message.reply_text("Введите user_id для поиска:")
        return ADMIN_USER_DETAIL

    elif text == "Выблокированные":
        cursor = conn.cursor()
        cursor.execute('SELECT user_id, reason, blocked_at FROM blocked_users ORDER BY blocked_at DESC')
        rows = cursor.fetchall()
        conn.close()
        if rows:
            report = "Заблокированные пользователи:\n"
            for user_id, reason, blocked_at in rows:
                report += f"ID: {user_id}, причина: {reason}, заблокирован: {blocked_at}\n"
            keyboard = [[KeyboardButton("Разблокировать"), KeyboardButton("Назад к пользователям")]]
            reply_markup = ReplyKeyboardMarkup(keyboard, resize_keyboard=True)
            await update.message.reply_text(report, reply_markup=reply_markup)
            context.user_data['blocked_users'] = rows
            return ADMIN_BLOCK_USER
        else:
            await update.message.reply_text("Нет заблокированных пользователей.")
            return ADMIN_USERS_STATE

    elif text == "Назад":
        keyboard = [
            [KeyboardButton("📊 Статистика")],
            [KeyboardButton("👥 Пользователи")],
            [KeyboardButton("📢 Рассылка")],
            [KeyboardButton("⚙️ Настройки")],
            [KeyboardButton("📋 Отчеты")],
            [KeyboardButton("🚪 Выход")],
        ]
        reply_markup = ReplyKeyboardMarkup(keyboard, resize_keyboard=True, one_time_keyboard=True)
        await update.message.reply_text("Админ-панель. Выберите раздел:", reply_markup=reply_markup)
        return ADMIN_CHOOSING

    conn.close()
    return ADMIN_USERS_STATE

async def start_admin(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    print(f"start_admin called by user {update.effective_user.id}")
    # Normalize ADMIN_USERS to list
    admins = ADMIN_USERS if isinstance(ADMIN_USERS, list) else [ADMIN_USERS]

    if update.effective_user.id not in admins:
        print(f"User {update.effective_user.id} not admin, denying access")
        await update.message.reply_text("🚫 Доступ запрещен.")
        return ConversationHandler.END
    print(f"User {update.effective_user.id} is admin, showing panel")
    keyboard = [
        [KeyboardButton("📊 Статистика")],
        [KeyboardButton("👥 Пользователи")],
        [KeyboardButton("📢 Рассылка")],
        [KeyboardButton("⚙️ Настройки")],
        [KeyboardButton("📋 Отчеты")],
        [KeyboardButton("📝 Жалобы")],
        [KeyboardButton("🚪 Выход")],
    ]
    reply_markup = ReplyKeyboardMarkup(keyboard, resize_keyboard=True, one_time_keyboard=True)
    await update.message.reply_text("Админ-панель. Выберите раздел:", reply_markup=reply_markup)
    return ADMIN_CHOOSING

async def admin_choosing(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    text = update.message.text.strip()
    if text == "📊 Статистика":
        keyboard = [
            [KeyboardButton("Общая статистика")],
            [KeyboardButton("По дням (последние 7)")],
            [KeyboardButton("По услугам дня")],
            [KeyboardButton("Назад")],
        ]
        reply_markup = ReplyKeyboardMarkup(keyboard, resize_keyboard=True, one_time_keyboard=True)
        await update.message.reply_text("Выберите отчет:", reply_markup=reply_markup)
        return ADMIN_STATS
    elif text == "👥 Пользователи":
        keyboard = [
            [KeyboardButton("Список активных (топ 10)")],
            [KeyboardButton("Поиск по ID")],
            [KeyboardButton("Выблокированные")],
            [KeyboardButton("Назад")],
        ]
        reply_markup = ReplyKeyboardMarkup(keyboard, resize_keyboard=True, one_time_keyboard=True)
        await update.message.reply_text("Управление пользователями:", reply_markup=reply_markup)
        return ADMIN_USERS_STATE
    elif text == "📢 Рассылка":
        keyboard = [
            [KeyboardButton("Всем пользователям")],
            [KeyboardButton("Активным за неделю")],
            [KeyboardButton("Назад")],
        ]
        reply_markup = ReplyKeyboardMarkup(keyboard, resize_keyboard=True, one_time_keyboard=True)
        await update.message.reply_text("Выберите цель рассылки:", reply_markup=reply_markup)
        return ADMIN_BROADCAST
    elif text == "⚙️ Настройки":
        keyboard = [
            [KeyboardButton("Лимиты запросов")],
            [KeyboardButton("Промпты")],
            [KeyboardButton("Назад")],
        ]
        reply_markup = ReplyKeyboardMarkup(keyboard, resize_keyboard=True, one_time_keyboard=True)
        await update.message.reply_text("Настройки бота:", reply_markup=reply_markup)
        return ADMIN_SETTINGS
    elif text == "📋 Отчеты":
        keyboard = [
            [KeyboardButton("Нагрузка API")],
            [KeyboardButton("Популярные вопросы")],
            [KeyboardButton("Назад")],
        ]
        reply_markup = ReplyKeyboardMarkup(keyboard, resize_keyboard=True, one_time_keyboard=True)
        await update.message.reply_text("Отчеты:", reply_markup=reply_markup)
        return ADMIN_REPORTS
    elif text == "📝 Жалобы":
        keyboard = [
            [KeyboardButton("Неспешные жалобы")],
            [KeyboardButton("Все жалобы")],
            [KeyboardButton("Назад")],
        ]
        reply_markup = ReplyKeyboardMarkup(keyboard, resize_keyboard=True, one_time_keyboard=True)
        await update.message.reply_text("Управление жалобами:", reply_markup=reply_markup)
        return ADMIN_COMPLAINTS_CHOOSING
    elif text == "🚪 Выход":
        keyboard = [
            [KeyboardButton(SERVICES['natal']['name'])],
            [KeyboardButton(SERVICES['free_question']['name'])],
            [KeyboardButton(SERVICES['spread_3']['name'])],
            [KeyboardButton(SERVICES['matrix']['name'])],
        ]
        reply_markup = ReplyKeyboardMarkup(keyboard, resize_keyboard=True, one_time_keyboard=True)
        await update.message.reply_text("🃏 Привет! Я таро-бот. Выбери услугу:", reply_markup=reply_markup)
        return CHOOSING_SERVICE
    return ADMIN_CHOOSING

def main() -> None:
    persistence = SQLitePersistence()
    application = Application.builder().token(TELEGRAM_TOKEN).persistence(persistence).build()



    conv_handler = ConversationHandler(
        entry_points=[CommandHandler("start", start), CommandHandler("admin", start_admin), CommandHandler("myid", myid_handler)],
        states={
            CHOOSING_SERVICE: [MessageHandler(filters.TEXT, service_chosen)],
            WAITING_BIRTHDATE: [MessageHandler(filters.TEXT, birthdate_received)],
            WAITING_MESSAGE: [MessageHandler(filters.TEXT, message_received)],
            # Admin states
            ADMIN_CHOOSING: [MessageHandler(filters.TEXT, admin_choosing)],
            ADMIN_STATS: [MessageHandler(filters.TEXT, admin_stats)],
            ADMIN_USERS_STATE: [MessageHandler(filters.TEXT, admin_users)],
            ADMIN_USERS_LIST: [MessageHandler(filters.TEXT, admin_users_list)],
            ADMIN_USER_DETAIL: [MessageHandler(filters.TEXT, admin_users_detail)],
            ADMIN_BLOCK_USER: [MessageHandler(filters.TEXT, admin_block_user)],
            ADMIN_BROADCAST: [MessageHandler(filters.TEXT, admin_broadcast)],
            ADMIN_BROADCAST_TEXT: [MessageHandler(filters.TEXT, admin_broadcast_text)],
            ADMIN_BROADCAST_CONFIRM: [MessageHandler(filters.TEXT, admin_broadcast_confirm)],
            ADMIN_SETTINGS: [MessageHandler(filters.TEXT, admin_settings)],
            ADMIN_SET_LIMIT: [MessageHandler(filters.TEXT, admin_set_limit)],
            ADMIN_SETTINGS_PROMPTS: [MessageHandler(filters.TEXT, admin_settings_prompts)],
            ADMIN_EDIT_PROMPT: [MessageHandler(filters.TEXT, admin_edit_prompt)],
            ADMIN_REPORTS: [MessageHandler(filters.TEXT, admin_reports)],
            ADMIN_COMPLAINT_RESPOND: [MessageHandler(filters.TEXT, admin_complaint_respond)],
            COMPLAINT_INPUT: [MessageHandler(filters.TEXT, complaint_input)],
            ADMIN_COMPLAINTS_CHOOSING: [MessageHandler(filters.TEXT, admin_complaints_choosing), CallbackQueryHandler(admin_complaint_callback, pattern=r'^complaint_')],
        },
        fallbacks=[CommandHandler("cancel", cancel), CallbackQueryHandler(restart_inline, pattern='^start$')],
    )
    application.add_handler(conv_handler)
    application.run_polling(drop_pending_updates=True, allowed_updates=Update.ALL_TYPES)

async def admin_users_detail(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    text = update.message.text.strip()

    # Handle button presses
    if text == "Заблокировать":
        await update.message.reply_text("Введите причину блокировки:")
        return ADMIN_BLOCK_USER
    elif text == "Разблокировать":
        selected_user = context.user_data.get('selected_user')
        if selected_user:
            conn = sqlite3.connect('bot_data.db')
            conn.execute('DELETE FROM blocked_users WHERE user_id = ?', (selected_user,))
            conn.commit()
            conn.close()
            await log_admin_action(context, update.effective_user.id, "unblock_user", f"User {selected_user}")
            await update.message.reply_text(f"Пользователь {selected_user} разблокирован.")
        else:
            await update.message.reply_text("Пользователь не выбран.")
        keyboard = [
            [KeyboardButton("Список активных (топ 10)")],
            [KeyboardButton("Поиск по ID")],
            [KeyboardButton("Выблокированные")],
            [KeyboardButton("Назад")],
        ]
        reply_markup = ReplyKeyboardMarkup(keyboard, resize_keyboard=True, one_time_keyboard=True)
        await update.message.reply_text("Управление пользователями:", reply_markup=reply_markup)
        return ADMIN_USERS_STATE
    elif text == "Назад к пользователям":
        keyboard = [
            [KeyboardButton("Список активных (топ 10)")],
            [KeyboardButton("Поиск по ID")],
            [KeyboardButton("Выблокированные")],
            [KeyboardButton("Назад")],
        ]
        reply_markup = ReplyKeyboardMarkup(keyboard, resize_keyboard=True, one_time_keyboard=True)
        await update.message.reply_text("Управление пользователями:", reply_markup=reply_markup)
        return ADMIN_USERS_STATE

    # Parse user_id
    try:
        user_id = int(text)
    except ValueError:
        await update.message.reply_text("Неверный user_id. Попробуйте снова:")
        return ADMIN_USER_DETAIL

    conn = sqlite3.connect('bot_data.db')
    cursor = conn.cursor()

    # User stats
    cursor.execute('SELECT service, total, last_active FROM user_stats WHERE user_id = ?', (user_id,))
    stats = cursor.fetchall()

    # Totals
    cursor.execute('SELECT SUM(total) FROM user_stats WHERE user_id = ?', (user_id,))
    total = cursor.fetchone()[0] or 0

    # Is blocked?
    cursor.execute('SELECT reason, blocked_at FROM blocked_users WHERE user_id = ?', (user_id,))
    blocked = cursor.fetchone()

    conn.close()

    report = f"Пользователь ID: {user_id}\nОбщее количество запросов: {total}\n"
    if stats:
        report += "По услугам:\n"
        for service, cnt, last in stats:
            report += f"  {service}: {cnt} (последний: {last})\n"
    if blocked:
        report += f"Заблокирован: {blocked[0]} ({blocked[1]})"

    keyboard = [
        [KeyboardButton("Заблокировать"), KeyboardButton("Разблокировать")],
        [KeyboardButton("Назад к пользователям")]
    ]
    reply_markup = ReplyKeyboardMarkup(keyboard, resize_keyboard=True)
    await update.message.reply_text(report, reply_markup=reply_markup)
    context.user_data['selected_user'] = user_id
    return ADMIN_USER_DETAIL

async def admin_users_list(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    text = update.message.text.strip()
    if text == "Просмотреть детали":
        await update.message.reply_text("Введите индекс пользователя (0-9) для просмотра деталей:")
        return ADMIN_USERS_LIST
    elif text == "Назад к пользователям":
        keyboard = [
            [KeyboardButton("Список активных (топ 10)")],
            [KeyboardButton("Поиск по ID")],
            [KeyboardButton("Выблокированные")],
            [KeyboardButton("Назад")],
        ]
        reply_markup = ReplyKeyboardMarkup(keyboard, resize_keyboard=True, one_time_keyboard=True)
        await update.message.reply_text("Управление пользователями:", reply_markup=reply_markup)
        return ADMIN_USERS_STATE
    else:
        try:
            idx = int(text)
            user_list = context.user_data.get('user_list', [])
            if 0 <= idx < len(user_list):
                user_id = user_list[idx]
                context.user_data['selected_user'] = user_id
                await update.message.reply_text(f"Просматриваем детали для {user_id}...")
                # Reload to show details
                return await admin_users_detail(Update(update_id=update.update_id, message=update.message._replace(text=str(user_id))), context)
            else:
                await update.message.reply_text("Неверный индекс. Попробуйте 0-9:")
                return ADMIN_USERS_LIST
        except ValueError:
            await update.message.reply_text("Введите число от 0 до 9:")
            return ADMIN_USERS_LIST

async def admin_block_user(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    text = update.message.text.strip()
    selected_user = context.user_data.get('selected_user')
    reason_needed = context.user_data.get('block_reason_needed', False)
    blocked_users = context.user_data.get('blocked_users', [])

    if text == "Назад к пользователям":
        context.user_data.pop('block_reason_needed', None)
        keyboard = [
            [KeyboardButton("Список активных (топ 10)")],
            [KeyboardButton("Поиск по ID")],
            [KeyboardButton("Выблокированные")],
            [KeyboardButton("Назад")],
        ]
        reply_markup = ReplyKeyboardMarkup(keyboard, resize_keyboard=True, one_time_keyboard=True)
        await update.message.reply_text("Управление пользователями:", reply_markup=reply_markup)
        return ADMIN_USERS_STATE

    if reason_needed and selected_user:
        # This is the reason for blocking
        reason = text
        now = datetime.datetime.now().isoformat()
        conn = sqlite3.connect('bot_data.db')
        conn.execute('REPLACE INTO blocked_users (user_id, reason, blocked_at) VALUES (?, ?, ?)', (selected_user, reason, now))
        conn.commit()
        conn.close()
        await log_admin_action(context, update.effective_user.id, "block_user", f"User {selected_user}, reason: {reason}")
        await update.message.reply_text(f"Пользователь {selected_user} заблокирован. Причина: {reason}")
        context.user_data.pop('block_reason_needed', None)
        keyboard = [
            [KeyboardButton("Список активных (топ 10)")],
            [KeyboardButton("Поиск по ID")],
            [KeyboardButton("Выблокированные")],
            [KeyboardButton("Назад")],
        ]
        reply_markup = ReplyKeyboardMarkup(keyboard, resize_keyboard=True, one_time_keyboard=True)
        await update.message.reply_text("Управление пользователями:", reply_markup=reply_markup)
        return ADMIN_USERS_STATE

    if blocked_users and text == "Разблокировать":
        if not blocked_users:
            await update.message.reply_text("Нет пользователей для разблокировки.")
            return ADMIN_BLOCK_USER
        await update.message.reply_text("Введите индекс заблокированного пользователя (0-...) для разблокировки:")
        return ADMIN_BLOCK_USER

    # Handle unblock index
    try:
        idx = int(text)
        if blocked_users and 0 <= idx < len(blocked_users):
            user_id = blocked_users[idx][0]
            conn = sqlite3.connect('bot_data.db')
            conn.execute('DELETE FROM blocked_users WHERE user_id = ?', (user_id,))
            conn.commit()
            conn.close()
            # Log action
            await log_admin_action(context, update.effective_user.id, "unblock_user", f"User {user_id}")
            await update.message.reply_text(f"Пользователь {user_id} разблокирован.")
            # Back to blocked list
            cursor = conn.cursor()
            cursor.execute('SELECT user_id, reason, blocked_at FROM blocked_users ORDER BY blocked_at DESC')
            rows = cursor.fetchall()
            conn.close()
            if rows:
                report = "Заблокированные пользователи:\n"
                for user_id, reason, blocked_at in rows:
                    report += f"ID: {user_id}, причина: {reason}, заблокирован: {blocked_at}\n"
                keyboard = [[KeyboardButton("Разблокировать"), KeyboardButton("Назад к пользователям")]]
                reply_markup = ReplyKeyboardMarkup(keyboard, resize_keyboard=True)
                await update.message.reply_text(report, reply_markup=reply_markup)
                context.user_data['blocked_users'] = rows
                return ADMIN_BLOCK_USER
            else:
                await update.message.reply_text("Нет заблокированных пользователей.")
                keyboard = [
                    [KeyboardButton("Список активных (топ 10)")],
                    [KeyboardButton("Поиск по ID")],
                    [KeyboardButton("Выблокированные")],
                    [KeyboardButton("Назад")],
                ]
                reply_markup = ReplyKeyboardMarkup(keyboard, resize_keyboard=True, one_time_keyboard=True)
                await update.message.reply_text("Управление пользователями:", reply_markup=reply_markup)
                return ADMIN_USERS_STATE
        else:
            await update.message.reply_text("Неверный индекс.")
            return ADMIN_BLOCK_USER
    except ValueError:
        await update.message.reply_text("Введите индекс для разблокировки:")
        return ADMIN_BLOCK_USER

    # For block new user
    if selected_user:
        if text == "Заблокировать":
            context.user_data['block_reason_needed'] = True
            await update.message.reply_text("Введите причину блокировки:")
            return ADMIN_BLOCK_USER
        elif text == "Разблокировать":
            conn = sqlite3.connect('bot_data.db')
            conn.execute('DELETE FROM blocked_users WHERE user_id = ?', (selected_user,))
            conn.commit()
            conn.close()
            await log_admin_action(context, update.effective_user.id, "unblock_user", f"User {selected_user}")
            await update.message.reply_text(f"Пользователь {selected_user} разблокирован.")
        else:
            # This should not happen if reason_needed is set
            pass

    keyboard = [
        [KeyboardButton("Список активных (топ 10)")],
        [KeyboardButton("Поиск по ID")],
        [KeyboardButton("Выблокированные")],
        [KeyboardButton("Назад")],
    ]
    reply_markup = ReplyKeyboardMarkup(keyboard, resize_keyboard=True, one_time_keyboard=True)
    await update.message.reply_text("Управление пользователями:", reply_markup=reply_markup)
    return ADMIN_USERS_STATE

async def log_admin_action(context: ContextTypes.DEFAULT_TYPE, admin_id: int, action: str, details: str):
    now = datetime.datetime.now().isoformat()
    conn = sqlite3.connect('bot_data.db')
    conn.execute('INSERT INTO admin_logs (timestamp, user_id, action, details) VALUES (?, ?, ?, ?)', (now, admin_id, action, details))
    conn.commit()
    conn.close()

async def admin_broadcast(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    text = update.message.text.strip()
    if text == "Всем пользователям":
        context.user_data['broadcast_target'] = 'all'
        await update.message.reply_text("Введите текст рассылки:")
        return ADMIN_BROADCAST_TEXT
    elif text == "Активным за неделю":
        context.user_data['broadcast_target'] = 'active_week'
        await update.message.reply_text("Введите текст рассылки:")
        return ADMIN_BROADCAST_TEXT
    elif text == "Назад":
        keyboard = [
            [KeyboardButton("📊 Статистика")],
            [KeyboardButton("👥 Пользователи")],
            [KeyboardButton("📢 Рассылка")],
            [KeyboardButton("⚙️ Настройки")],
            [KeyboardButton("📋 Отчеты")],
            [KeyboardButton("🚪 Выход")],
        ]
        reply_markup = ReplyKeyboardMarkup(keyboard, resize_keyboard=True, one_time_keyboard=True)
        await update.message.reply_text("Админ-панель. Выберите раздел:", reply_markup=reply_markup)
        return ADMIN_CHOOSING
    return ADMIN_BROADCAST

async def admin_broadcast_text(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    message = update.message.text.strip()
    context.user_data['broadcast_message'] = message
    keyboard = [[KeyboardButton("Подтвердить отправку"), KeyboardButton("Отменить")]]
    reply_markup = ReplyKeyboardMarkup(keyboard, resize_keyboard=True)
    target = "всем пользователям" if context.user_data.get('broadcast_target') == 'all' else "активным за неделю"
    await update.message.reply_text(f"Текст рассылки: {message}\nЦель: {target}\nПодтвердить?", reply_markup=reply_markup)
    return ADMIN_BROADCAST_CONFIRM

async def admin_broadcast_confirm(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    text = update.message.text.strip()
    if text == "Подтвердить отправку":
        target = context.user_data.get('broadcast_target')
        message = context.user_data.get('broadcast_message')

        # Get users
        conn = sqlite3.connect('bot_data.db')
        cursor = conn.cursor()
        if target == 'all':
            cursor.execute('SELECT DISTINCT user_id FROM user_stats')
        elif target == 'active_week':
            week_ago = str(datetime.date.today() - datetime.timedelta(days=7))
            cursor.execute('SELECT DISTINCT user_id FROM user_stats WHERE last_active >= ?', (week_ago,))
        users = [row[0] for row in cursor.fetchall()]
        conn.close()

        sent = 0
        for user_id in users:
            try:
                await update.get_bot().send_message(chat_id=user_id, text=f"📢 Рассылка от админа:\n{message}")
                sent += 1
                await asyncio.sleep(0.1)  # Пауза для избежания спама
            except Exception as e:
                print(f"Error sending to {user_id}: {e}")

        # Log broadcast
        now = datetime.datetime.now().isoformat()
        conn = sqlite3.connect('bot_data.db')
        conn.execute('INSERT INTO broadcast_logs (timestamp, admin_id, target, message, sent_count) VALUES (?, ?, ?, ?, ?)', 
                     (now, update.effective_user.id, target, message, sent))
        conn.commit()
        conn.close()

        await log_admin_action(context, update.effective_user.id, "broadcast", f"Sent to {sent} users, target: {target}")
        await update.message.reply_text(f"Рассылка отправлена {sent} пользователям.")
    elif text == "Отменить":
        await update.message.reply_text("Рассылка отменена.")
    keyboard = [
        [KeyboardButton("📊 Статистика")],
        [KeyboardButton("👥 Пользователи")],
        [KeyboardButton("📢 Рассылка")],
        [KeyboardButton("⚙️ Настройки")],
        [KeyboardButton("📋 Отчеты")],
        [KeyboardButton("🚪 Выход")],
    ]
    reply_markup = ReplyKeyboardMarkup(keyboard, resize_keyboard=True, one_time_keyboard=True)
    await update.message.reply_text("Админ-панель. Выберите раздел:", reply_markup=reply_markup)
    return ADMIN_CHOOSING

async def admin_settings(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    text = update.message.text.strip()
    if text == "Лимиты запросов":
        conn = sqlite3.connect('bot_data.db')
        cursor = conn.cursor()
        cursor.execute('SELECT value FROM settings WHERE key = ?', ('default_limit',))
        row = cursor.fetchone()
        conn.close()
        current = row[0] if row else "3"
        await update.message.reply_text(f"Текущий лимит: {current}. Введите новый лимит (число):")
        return ADMIN_SET_LIMIT
    elif text == "Промпты":
        keyboard = [
            [KeyboardButton("natal")],
            [KeyboardButton("free_question")],
            [KeyboardButton("spread_3")],
            [KeyboardButton("matrix")],
            [KeyboardButton("Назад")],
        ]
        reply_markup = ReplyKeyboardMarkup(keyboard, resize_keyboard=True)
        await update.message.reply_text("Выберите услугу для редактирования промпта:", reply_markup=reply_markup)
        return ADMIN_SETTINGS_PROMPTS
    elif text == "Назад":
        keyboard = [
            [KeyboardButton("📊 Статистика")],
            [KeyboardButton("👥 Пользователи")],
            [KeyboardButton("📢 Рассылка")],
            [KeyboardButton("⚙️ Настройки")],
            [KeyboardButton("📋 Отчеты")],
            [KeyboardButton("🚪 Выход")],
        ]
        reply_markup = ReplyKeyboardMarkup(keyboard, resize_keyboard=True, one_time_keyboard=True)
        await update.message.reply_text("Админ-панель. Выберите раздел:", reply_markup=reply_markup)
        return ADMIN_CHOOSING
    return ADMIN_SETTINGS

async def admin_set_limit(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    text = update.message.text.strip()
    try:
        limit = int(text)
        if limit < 0:
            raise ValueError
        conn = sqlite3.connect('bot_data.db')
        conn.execute('REPLACE INTO settings (key, value) VALUES (?, ?)', ('default_limit', str(limit)))
        conn.commit()
        conn.close()
        await log_admin_action(context, update.effective_user.id, "set_limit", f"New limit: {limit}")
        await update.message.reply_text(f"Лимит установлен: {limit}")
    except ValueError:
        await update.message.reply_text("Введите корректное число:")
        return ADMIN_SET_LIMIT
    keyboard = [
        [KeyboardButton("Лимиты запросов")],
        [KeyboardButton("Промпты")],
        [KeyboardButton("Назад")],
    ]
    reply_markup = ReplyKeyboardMarkup(keyboard, resize_keyboard=True, one_time_keyboard=True)
    await update.message.reply_text("Настройки бота:", reply_markup=reply_markup)
    return ADMIN_SETTINGS

async def admin_settings_prompts(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    text = update.message.text.strip()
    if text in SERVICES:
        context.user_data['edit_service'] = text
        prompt = SERVICES[text]['prompt']
        await update.message.reply_text(f"Текущий промпт для {text}:\n{prompt[:500]}...\n\nВведите новый промпт (или 'отмена' для отмены):")
        return ADMIN_EDIT_PROMPT
    elif text == "Назад":
        keyboard = [
            [KeyboardButton("Лимиты запросов")],
            [KeyboardButton("Промпты")],
            [KeyboardButton("Назад")],
        ]
        reply_markup = ReplyKeyboardMarkup(keyboard, resize_keyboard=True, one_time_keyboard=True)
        await update.message.reply_text("Настройки бота:", reply_markup=reply_markup)
        return ADMIN_SETTINGS
    return ADMIN_SETTINGS_PROMPTS

async def admin_edit_prompt(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    text = update.message.text.strip()
    if text.lower() == "отмена":
        await update.message.reply_text("Отменено.")
    else:
        service = context.user_data.get('edit_service')
        if service:
            # Save to global? But better save to settings
            key = f'prompt_{service}'
            conn = sqlite3.connect('bot_data.db')
            conn.execute('REPLACE INTO settings (key, value) VALUES (?, ?)', (key, text))
            conn.commit()
            conn.close()
            await log_admin_action(context, update.effective_user.id, "edit_prompt", f"Service: {service}")
            await update.message.reply_text(f"Промпт для {service} обновлен.")
        else:
            await update.message.reply_text("Ошибка.")
    keyboard = [
        [KeyboardButton("Лимиты запросов")],
        [KeyboardButton("Промпты")],
        [KeyboardButton("Назад")],
    ]
    reply_markup = ReplyKeyboardMarkup(keyboard, resize_keyboard=True, one_time_keyboard=True)
    await update.message.reply_text("Настройки бота:", reply_markup=reply_markup)
    return ADMIN_SETTINGS

async def admin_reports(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    text = update.message.text.strip()
    if text == "Нагрузка API":
        # Requests per hour/day last week
        conn = sqlite3.connect('bot_data.db')
        cursor = conn.cursor()
        report = "Нагрузка API (последние 7 дней):\n"
        days = [str(datetime.date.today() - datetime.timedelta(days=i)) for i in range(7)]
        for day in days:
            cursor.execute('SELECT sum(total) FROM daily_stats WHERE date = ?', (day,))
            total = cursor.fetchone()[0] or 0
            per_hour = total // 24
            report += f"{day}: всего {total}, в час ~{per_hour}\n"
        conn.close()
        await update.message.reply_text(report)
        return ADMIN_REPORTS
    elif text == "Популярные вопросы":
        # Popular questions - need to aggregate from history or user_data, but history is in user_data
        # For simplicity, show most used services
        conn = sqlite3.connect('bot_data.db')
        cursor = conn.cursor()
        cursor.execute('SELECT service, sum(total) as total FROM daily_stats GROUP BY service ORDER BY total DESC LIMIT 5')
        rows = cursor.fetchall()
        conn.close()
        report = "Популярные услуги:\n"
        for service, total in rows:
            report += f"{service}: {total}\n"
        await update.message.reply_text(report or "Нет данных")
        return ADMIN_REPORTS
    elif text == "Назад":
        keyboard = [
            [KeyboardButton("📊 Статистика")],
            [KeyboardButton("👥 Пользователи")],
            [KeyboardButton("📢 Рассылка")],
            [KeyboardButton("⚙️ Настройки")],
            [KeyboardButton("📋 Отчеты")],
            [KeyboardButton("🚪 Выход")],
        ]
        reply_markup = ReplyKeyboardMarkup(keyboard, resize_keyboard=True, one_time_keyboard=True)
        await update.message.reply_text("Админ-панель. Выберите раздел:", reply_markup=reply_markup)
        return ADMIN_CHOOSING
    return ADMIN_REPORTS

async def admin_complaints_choosing(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    text = update.message.text.strip()
    print(f"DEBUG: admin_complaints_choosing called")
    conn = sqlite3.connect('bot_data.db')
    cursor = conn.cursor()

    if text == "Неспешные жалобы":
        cursor.execute("SELECT id, user_id, complaint_text FROM user_complaints WHERE status = 'Ожидает' ORDER BY timestamp DESC")
        rows = cursor.fetchall()
        conn.close()

        if not rows:
            print(f"DEBUG: No pending complaints")
            await update.message.reply_text("Нет нерешённых жалоб.")
            return ADMIN_COMPLAINTS_CHOOSING

        for row in rows:
            id_str, user_id, text_short = row
            text_short = text_short[:100] + '...' if len(text_short) > 100 else text_short
            inline_keyboard = [
                InlineKeyboardButton("Просмотреть", callback_data=f"complaint_view_{id_str}"),
                InlineKeyboardButton("Решить", callback_data=f"complaint_resolve_{id_str}")
            ]
            await update.message.reply_text(f"ID {id_str}, Пользователь {user_id}: {text_short}", reply_markup=InlineKeyboardMarkup([inline_keyboard]))

        return ADMIN_COMPLAINTS_CHOOSING

    elif text == "Все жалобы":
        cursor.execute("SELECT id, user_id, complaint_text FROM user_complaints ORDER BY timestamp DESC LIMIT 10")
        rows = cursor.fetchall()
        conn.close()

        if not rows:
            print(f"DEBUG: No complaints")
            await update.message.reply_text("Нет жалоб.")
            return ADMIN_COMPLAINTS_CHOOSING

        for row in rows:
            id_str, user_id, text_short = row
            text_short = text_short[:100] + '...' if len(text_short) > 100 else text_short
            inline_keyboard = [InlineKeyboardButton("Просмотреть", callback_data=f"complaint_view_{id_str}")]
            await update.message.reply_text(f"ID {id_str}, Пользователь {user_id}: {text_short}", reply_markup=InlineKeyboardMarkup([inline_keyboard]))

        return ADMIN_COMPLAINTS_CHOOSING

    elif text == "Назад":
        keyboard = [
            [KeyboardButton("📊 Статистика")],
            [KeyboardButton("👥 Пользователи")],
            [KeyboardButton("📢 Рассылка")],
            [KeyboardButton("⚙️ Настройки")],
            [KeyboardButton("📋 Отчеты")],
            [KeyboardButton("📝 Жалобы")],
            [KeyboardButton("🚪 Выход")],
        ]
        reply_markup = ReplyKeyboardMarkup(keyboard, resize_keyboard=True, one_time_keyboard=True)
        await update.message.reply_text("Админ-панель. Выберите раздел:", reply_markup=reply_markup)
        return ADMIN_CHOOSING

    return ADMIN_COMPLAINTS_CHOOSING

async def admin_complaint_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    print(f"DEBUG: admin_complaint_callback called")
    query = update.callback_query
    await query.answer()
    data = query.data
    print(f"DEBUG: callback data {data}")

    if data.startswith('complaint_view_'):
        id_str = data[len('complaint_view_'):]
        id = int(id_str)
        print(f"DEBUG: viewing complaint {id}")
        conn = sqlite3.connect('bot_data.db')
        cursor = conn.cursor()
        cursor.execute("SELECT id, user_id, complaint_text, timestamp, status, admin_response FROM user_complaints WHERE id = ?", (id,))
        row = cursor.fetchone()
        conn.close()

        if row:
            id, user_id, complaint_text, timestamp, status, admin_response = row
            text = f"ID жалобы: {id}\nID пользователя: {user_id}\nТекст жалобы: {complaint_text}\nВремя: {timestamp}\nСтатус: {status}"
            if admin_response:
                text += f"\nОтвет: {admin_response}"
            await query.edit_message_text(text, reply_markup=InlineKeyboardMarkup([
                [InlineKeyboardButton("Ответить", callback_data=f"complaint_respond_{id}"),
                 InlineKeyboardButton("Решить", callback_data=f"complaint_resolve_{id}")],
            ]))

    elif data.startswith('complaint_resolve_'):
        id_str = data[len('complaint_resolve_'):]
        id = int(id_str)
        print(f"DEBUG: resolving complaint {id}")
        conn = sqlite3.connect('bot_data.db')
        conn.execute("UPDATE user_complaints SET status = 'Решена' WHERE id = ?", (id,))
        conn.commit()
        conn.close()
        await log_admin_action(context, query.from_user.id, "resolve_complaint", f"Complaint {id}")
        await query.edit_message_text("Жалоба решена.")

    elif data.startswith('complaint_respond_'):
        id_str = data[len('complaint_respond_'):]
        id = int(id_str)
        print(f"DEBUG: responding to complaint {id}")
        context.user_data['complaint_id'] = id
        await query.message.chat.send_message("Введите ответ на жалобу:")
        return ADMIN_COMPLAINT_RESPOND

    return ADMIN_COMPLAINTS_CHOOSING

async def admin_complaint_respond(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    print(f"DEBUG: admin_complaint_respond called")
    text = update.message.text.strip()
    print(f"DEBUG: response text {text}")
    id = context.user_data.get('complaint_id')
    print(f"DEBUG: complaint id {id}")
    if not id:
        await update.message.reply_text("Ошибка: нет жалобы для ответа.")
        return ADMIN_COMPLAINTS_CHOOSING

    conn = sqlite3.connect('bot_data.db')
    cursor = conn.cursor()
    cursor.execute("SELECT user_id FROM user_complaints WHERE id = ?", (id,))
    row = cursor.fetchone()
    if not row:
        await update.message.reply_text("Жалоба не найдена.")
        conn.close()
        return ADMIN_COMPLAINTS_CHOOSING

    user_id = row[0]
    cursor.execute("UPDATE user_complaints SET status = 'Решена', admin_response = ? WHERE id = ?", (text, id))
    conn.commit()
    conn.close()

    try:
        print(f"DEBUG: sending response to {user_id}")
        await update.get_bot().send_message(chat_id=user_id, text=f"Ответ на вашу жалобу: {text}")
        await log_admin_action(context, update.effective_user.id, "respond_complaint", f"Sent to {user_id} for complaint {id}")
        await update.message.reply_text(f"Ответ отправлен пользователю {user_id}.")
    except Exception as e:
        await update.message.reply_text(f"Ошибка отправки: {e}")

    keyboard = [
        [KeyboardButton("Неспешные жалобы")],
        [KeyboardButton("Все жалобы")],
        [KeyboardButton("Назад")],
    ]
    reply_markup = ReplyKeyboardMarkup(keyboard, resize_keyboard=True, one_time_keyboard=True)
    return ADMIN_COMPLAINTS_CHOOSING

if __name__ == '__main__':
    main()
