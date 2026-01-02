# bot.py
import os
import json
import sqlite3
import random
from datetime import datetime, date
from dotenv import load_dotenv
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import Application, CommandHandler, MessageHandler, CallbackQueryHandler, ContextTypes, filters

load_dotenv()

TOKEN = os.getenv("TELEGRAM_TOKEN")
DB_NAME = "database.db"
QUESTIONS_FILE = "data/questions.json"
ESSAY_PROMPTS_FILE = "data/essays_prompts.json"

# Загрузка вопросов
with open(QUESTIONS_FILE, 'r', encoding='utf-8') as f:
    QUESTIONS = json.load(f)

with open(ESSAY_PROMPTS_FILE, 'r', encoding='utf-8') as f:
    ESSAY_PROMPTS = json.load(f)

# ====== ВСПОМОГАТЕЛЬНЫЕ ФУНКЦИИ ======

def get_db_connection():
    return sqlite3.connect(DB_NAME)

def register_user(update: Update):
    user = update.effective_user
    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute(
            "INSERT OR IGNORE INTO users (user_id, username, name, last_active) VALUES (?, ?, ?, ?)",
            (user.id, user.username, user.first_name, date.today())
        )
        conn.commit()

def get_user_profile(user_id):
    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM users WHERE user_id = ?", (user_id,))
        row = cursor.fetchone()
        if row:
            return dict(zip([col[0] for col in cursor.description], row))
        return None

def get_random_question(theme=None):
    if theme:
        questions = [q for q in QUESTIONS if q.get("theme") == theme]
    else:
        questions = [q for q in QUESTIONS if q["type"] == "task"]
    return random.choice(questions) if questions else None

def get_essay_prompt():
    return random.choice(ESSAY_PROMPTS)

def log_answer(user_id, question_id, is_correct):
    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute(
            "INSERT INTO progress (user_id, question_id, is_correct) VALUES (?, ?, ?)",
            (user_id, question_id, is_correct)
        )
        if is_correct:
            cursor.execute("UPDATE users SET points = points + 1 WHERE user_id = ?", (user_id,))
        conn.commit()

def get_user_progress(user_id):
    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT question_id FROM progress WHERE user_id = ?", (user_id,))
        return cursor.fetchall()  # Возвращает список кортежей: [(1,), (3,), ...]
    

# ====== КОМАНДЫ БОТА ======

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    register_user(update)
    user = update.effective_user
    keyboard = [
        [InlineKeyboardButton("📝 Ежедневное задание", callback_data="daily_task")],
        [InlineKeyboardButton("✍️ Написать сочинение", callback_data="essay")],
        [InlineKeyboardButton("📊 Мой прогресс", callback_data="stats")],
        [InlineKeyboardButton("💡 Теория", callback_data="theory")]
    ]
    reply_markup = InlineKeyboardMarkup(keyboard)
    await update.message.reply_text(
        f"Привет, {user.first_name}! 🌟\n\nЯ — твой персональный помощник по подготовке к ЕГЭ по русскому языку.\n\nВыбери, что хочешь сделать сегодня:",
        reply_markup=reply_markup
    )

async def button_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()

    user_id = query.from_user.id
    user = get_user_profile(user_id)

    if query.data == "daily_task":
        question = get_random_question()
        if not question:
            await query.edit_message_text("⚠️ Вопросы временно недоступны. Попробуйте позже.")
            return

        if question["type"] == "task":
            options = question["options"]
            buttons = [
                [InlineKeyboardButton(opt, callback_data=f"answer_{question['id']}_{opt}")]
                for opt in options
            ]
            reply_markup = InlineKeyboardMarkup(buttons)
            await query.edit_message_text(
                f"🔹 Задание {question['id']}:\n\n{question['text']}\n\nВыбери правильный ответ:",
                reply_markup=reply_markup
            )

    elif query.data.startswith("answer_"):
        _, q_id, selected = query.data.split("_")
        q_id = int(q_id)
        question = next((q for q in QUESTIONS if q["id"] == q_id), None)

        if not question:
            await query.edit_message_text("❌ Ошибка. Вопрос не найден.")
            return

        is_correct = (selected == question["correct"])
        log_answer(user_id, q_id, is_correct)

        text = f"✅ Правильно!" if is_correct else f"❌ Неправильно.\n\n"
        text += f"📌 Ответ: {question['correct']}\n\n"
        text += f"💡 Объяснение: {question['explanation']}"

        await query.edit_message_text(text)

    elif query.data == "essay":
        prompt = get_essay_prompt()
        context.user_data["current_essay_prompt"] = prompt["text"]
        await query.edit_message_text(
            f"✍️ Тема сочинения:\n\n\"{prompt['text']}\"\n\nНапишите текст до 300 слов. Когда закончите — просто отправьте сообщение. Я проверю его и дам обратную связь."
        )

    elif query.data == "stats":
        user = get_user_profile(user_id)
        points = user["points"]
        total_tasks = len([q for q in QUESTIONS if q["type"] == "task"])
        completed = len(get_user_progress(user_id))
        progress_pct = round((completed / total_tasks) * 100) if total_tasks > 0 else 0

        await query.edit_message_text(
            f"📊 Твой прогресс:\n\n"
            f"🎯 Баллов: {points}\n"
            f"📝 Решено заданий: {completed}/{total_tasks} ({progress_pct}%)\n"
            f"🗓️ Последняя активность: {user['last_active']}"
        )

    elif query.data == "theory":
        await query.edit_message_text(
            "📚 Теория за 2 минуты:\n\n"
            "🔹 Запятая перед 'как' ставится, если это сравнение: \n"
            "   *Он смотрел на неё, как на солнце.*\n"
            "🔹 Не ставится, если это обстоятельство: \n"
            "   *Он работал, как шахтёр.*\n\n"
            "Напиши /theory_next — и я пришлю следующее правило!"
        )

async def handle_essay_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if "current_essay_prompt" not in context.user_data:
        return

    essay_text = update.message.text
    prompt = context.user_data["current_essay_prompt"]

    # Простая оценка (можно улучшить NLP)
    word_count = len(essay_text.split())
    has_intro = "поэтому" in essay_text or "следовательно" in essay_text or "вывод" in essay_text
    has_examples = "например" in essay_text or "как" in essay_text and "доказательств" in essay_text
    score = min(24, 5 + (1 if has_intro else 0) + (1 if has_examples else 0) + (word_count >= 150))

    feedback = f"✔️ Объём: {word_count} слов\n"
    feedback += "✔️ Есть введение/заключение\n" if has_intro else "⚠️ Добавь введение и заключение\n"
    feedback += "✔️ Есть примеры\n" if has_examples else "⚠️ Приведи 1–2 примера из литературы или жизни\n"

    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute(
            "INSERT INTO essays (user_id, prompt, text, score, feedback) VALUES (?, ?, ?, ?, ?)",
            (update.effective_user.id, prompt, essay_text, score, feedback)
        )
        conn.commit()

    await update.message.reply_text(
        f"✅ Сочинение принято!\n\n"
        f"🏆 Оценка: {score}/24\n\n"
        f"{feedback}\n"
        f"📌 Совет: Пиши чётко, используй примеры из книг — это увеличивает баллы!"
    )
    del context.user_data["current_essay_prompt"]

async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "🤖 Команды бота:\n"
        "/start — начать работу\n"
        "/daily — получить ежедневное задание\n"
        "/essay — написать сочинение\n"
        "/stats — статистика\n"
        "/theory — правило дня\n\n"
        "Бот автоматически присылает задание каждый день в 8:00 по МСК (настройка в будущем)."
    )

async def daily_task(update: Update, context: ContextTypes.DEFAULT_TYPE):
    question = get_random_question()
    if not question:
        await update.message.reply_text("⚠️ Временно нет заданий.")
        return

    options = question["options"]
    buttons = [
        [InlineKeyboardButton(opt, callback_data=f"answer_{question['id']}_{opt}")]
        for opt in options
    ]
    reply_markup = InlineKeyboardMarkup(buttons)

    await update.message.reply_text(
        f"⏰ Ежедневное задание от РусскогоЕГЭ.Ру:\n\n"
        f"{question['text']}\n\n"
        f"Выбери ответ:",
        reply_markup=reply_markup
    )

# ====== ЗАПУСК БОТА ======

def main():
    application = Application.builder().token(TOKEN).build()

    application.add_handler(CommandHandler("start", start))
    application.add_handler(CommandHandler("help", help_command))
    application.add_handler(CommandHandler("daily", daily_task))
    application.add_handler(CommandHandler("essay", lambda u, c: button_handler(u, c)))  # Заглушка
    application.add_handler(CommandHandler("stats", lambda u, c: button_handler(u, c)))
    application.add_handler(CommandHandler("theory", lambda u, c: button_handler(u, c)))

    application.add_handler(CallbackQueryHandler(button_handler))
    application.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_essay_message))

    print("🚀 Бот запущен! Ждём сообщений...")
    application.run_polling()

if __name__ == '__main__':
    main()
