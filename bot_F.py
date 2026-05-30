import sqlite3
from telegram import (
    Update,
    ReplyKeyboardMarkup,
    InlineKeyboardMarkup,
    InlineKeyboardButton,
)
from telegram.ext import (
    Application,
    CommandHandler,
    MessageHandler,
    ConversationHandler,
    ContextTypes,
    filters,
    CallbackQueryHandler,
)

TOKEN = os.getenv("8887081024:AAHUbdsF_bdjCIDRdaidyT1CjGo3HZYgEog")

# ---------------- DATABASE ----------------
conn = sqlite3.connect("worldcup.db", check_same_thread=False)
cur = conn.cursor()

cur.execute("""
CREATE TABLE IF NOT EXISTS matches (
    match_id INTEGER PRIMARY KEY AUTOINCREMENT,
    team1 TEXT,
    team2 TEXT,
    score1 INTEGER,
    score2 INTEGER,
    is_finished INTEGER DEFAULT 0
)
""")

cur.execute("""
CREATE TABLE IF NOT EXISTS predictions (
    user_id INTEGER,
    username TEXT,
    match_id INTEGER,
    prediction TEXT,
    PRIMARY KEY (user_id, match_id)
)
""")

conn.commit()

# ---------------- STATES ----------------
ADD_TEAM1, ADD_TEAM2 = range(2)
PREDICT_MATCH, PREDICT_SCORE1, PREDICT_SCORE2 = range(2, 5)
RESULT_MATCH, RESULT_SCORE1, RESULT_SCORE2 = range(5, 8)

# ---------------- MENU ----------------
keyboard = [
    ["➕ اضافه کردن بازی"],
    ["📋 لیست بازی‌ها"],
    ["🎯 پیش‌بینی"],
    ["✅ ثبت نتیجه"],
    ["📊 نتایج"],
    ["🏆 جدول رده‌بندی"],
]

reply_markup = ReplyKeyboardMarkup(keyboard, resize_keyboard=True)

# ---------------- SCORE ----------------
def calc_points(pred, real):
    pa, pb = map(int, pred.split("-"))
    ra, rb = real

    def res(a, b):
        return "A" if a > b else "B" if a < b else "D"

    points = 0
    if res(pa, pb) == res(ra, rb):
        points += 1
    if pa == ra and pb == rb:
        points += 2
    return points

# =========================================================
# START
# =========================================================
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "⚽ ربات پیش‌بینی جام جهانی 2026 کلکده",
        reply_markup=reply_markup
    )

# =========================================================
# ADD MATCH
# =========================================================
async def add_match_start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("اسم تیم اول؟")
    return ADD_TEAM1

async def add_team1(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.user_data["team1"] = update.message.text
    await update.message.reply_text("اسم تیم دوم؟")
    return ADD_TEAM2

async def add_team2(update: Update, context: ContextTypes.DEFAULT_TYPE):
    team1 = context.user_data["team1"]
    team2 = update.message.text

    cur.execute("""
    INSERT INTO matches (team1, team2, is_finished)
    VALUES (?, ?, 0)
    """, (team1, team2))

    conn.commit()
    mid = cur.lastrowid

    await update.message.reply_text(
        f"✔ بازی اضافه شد\n{mid}: {team1} vs {team2}",
        reply_markup=reply_markup
    )
    return ConversationHandler.END

# =========================================================
# MATCH LIST
# =========================================================
async def matches(update: Update, context: ContextTypes.DEFAULT_TYPE):
    cur.execute("""
    SELECT match_id, team1, team2, is_finished
    FROM matches
    ORDER BY match_id ASC
    """)
    rows = cur.fetchall()

    msg = "⚽ لیست بازی‌ها\n\n"
    for m in rows:
        status = "✅" if m[3] else "🔥"
        msg += f"{status} {m[0]}: {m[1]} vs {m[2]}\n"

    await update.message.reply_text(msg)

# =========================================================
# INLINE MATCH PICKER (NEW 🧠)
# =========================================================
def build_match_keyboard(prefix: str):
    cur.execute("""
    SELECT match_id, team1, team2
    FROM matches
    WHERE is_finished=0
    """)
    rows = cur.fetchall()

    buttons = []
    for m in rows:
        buttons.append([
            InlineKeyboardButton(
                f"{m[1]} vs {m[2]}",
                callback_data=f"{prefix}:{m[0]}"
            )
        ])

    return InlineKeyboardMarkup(buttons)

# =========================================================
# PREDICT FLOW (INLINE)
# =========================================================
async def predict_start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "🎯 یک بازی انتخاب کن:",
        reply_markup=build_match_keyboard("PRED")
    )
    return PREDICT_MATCH

async def predict_match(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()

    match_id = int(query.data.split(":")[1])
    context.user_data["match_id"] = match_id

    cur.execute("SELECT team1, team2 FROM matches WHERE match_id=?", (match_id,))
    team1, team2 = cur.fetchone()

    context.user_data["team1_name"] = team1
    context.user_data["team2_name"] = team2

    await query.message.reply_text(f"گل {team1} ؟")
    return PREDICT_SCORE1

async def predict_score1(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.user_data["score1"] = update.message.text
    await update.message.reply_text(f"گل {context.user_data['team2_name']} ؟")
    return PREDICT_SCORE2

async def predict_score2(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    username = update.effective_user.username or "unknown"

    pred = f"{context.user_data['score1']}-{update.message.text}"

    cur.execute("""
    INSERT OR REPLACE INTO predictions VALUES (?, ?, ?, ?)
    """, (user_id, username, context.user_data["match_id"], pred))

    conn.commit()

    await update.message.reply_text("✔ پیش‌بینی ثبت شد", reply_markup=reply_markup)
    return ConversationHandler.END

# =========================================================
# RESULT FLOW (INLINE)
# =========================================================
async def result_start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "📊 انتخاب بازی برای ثبت نتیجه:",
        reply_markup=build_match_keyboard("RES")
    )
    return RESULT_MATCH

async def result_match(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()

    match_id = int(query.data.split(":")[1])
    context.user_data["result_match_id"] = match_id

    cur.execute("SELECT team1, team2 FROM matches WHERE match_id=?", (match_id,))
    t1, t2 = cur.fetchone()

    context.user_data["rt1"] = t1
    context.user_data["rt2"] = t2

    await query.message.reply_text(f"گل {t1} ؟")
    return RESULT_SCORE1

async def result_score1(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.user_data["r1"] = update.message.text
    await update.message.reply_text(f"گل {context.user_data['rt2']} ؟")
    return RESULT_SCORE2

async def result_score2(update: Update, context: ContextTypes.DEFAULT_TYPE):
    cur.execute("""
    UPDATE matches
    SET score1=?, score2=?, is_finished=1
    WHERE match_id=?
    """, (
        int(context.user_data["r1"]),
        int(update.message.text),
        context.user_data["result_match_id"]
    ))

    conn.commit()

    await update.message.reply_text("✔ نتیجه ثبت شد", reply_markup=reply_markup)
    return ConversationHandler.END

# =========================================================
# RESULTS (UNCHANGED)
# =========================================================
async def results(update: Update, context: ContextTypes.DEFAULT_TYPE):
    cur.execute("""
    SELECT match_id, team1, team2, score1, score2
    FROM matches
    WHERE is_finished=1
    ORDER BY match_id ASC
    """)

    rows = cur.fetchall()

    msg = "🏁 نتایج\n\n"
    for m in rows:
        msg += f"{m[0]}: {m[1]} vs {m[2]} ➜ {m[3]}-{m[4]}\n"

    await update.message.reply_text(msg)

# =========================================================
# LEADERBOARD (BUTTON STYLE TABLE 🧾)
# =========================================================
async def leaderboard(update: Update, context: ContextTypes.DEFAULT_TYPE):
    cur.execute("SELECT DISTINCT user_id, username FROM predictions")
    users = cur.fetchall()

    results = []

    for uid, uname in users:
        cur.execute("SELECT match_id, prediction FROM predictions WHERE user_id=?", (uid,))
        preds = cur.fetchall()

        total = 0
        for mid, pred in preds:
            cur.execute("SELECT score1, score2 FROM matches WHERE match_id=?", (mid,))
            m = cur.fetchone()
            if m and m[0] is not None:
                total += calc_points(pred, m)

        results.append((uname, total))

    results.sort(key=lambda x: x[1], reverse=True)

    buttons = []
    text = "🏆 جدول رده‌بندی\n\n"

    for i, (u, p) in enumerate(results, start=1):
        medal = "🥇" if i == 1 else "🥈" if i == 2 else "🥉" if i == 3 else "🔹"
        text += f"{medal} {i}. {u} — {p}\n"

        buttons.append([InlineKeyboardButton(f"{medal} {u}", callback_data="noop")])

    await update.message.reply_text(
        text,
        reply_markup=InlineKeyboardMarkup(buttons)
    )

# =========================================================
# MAIN
# =========================================================
def main():
    app = Application.builder().token(TOKEN).build()

    app.add_handler(CommandHandler("start", start))

    app.add_handler(MessageHandler(filters.Regex("^📋 لیست بازی‌ها$"), matches))
    app.add_handler(MessageHandler(filters.Regex("^📊 نتایج$"), results))

    app.add_handler(MessageHandler(filters.Regex("^🏆 جدول رده‌بندی$"), leaderboard))

    # conversations
    app.add_handler(ConversationHandler(
        entry_points=[MessageHandler(filters.Regex("^➕ اضافه کردن بازی$"), add_match_start)],
        states={
            ADD_TEAM1: [MessageHandler(filters.TEXT & ~filters.COMMAND, add_team1)],
            ADD_TEAM2: [MessageHandler(filters.TEXT & ~filters.COMMAND, add_team2)],
        },
        fallbacks=[]
    ))

    app.add_handler(ConversationHandler(
        entry_points=[MessageHandler(filters.Regex("^🎯 پیش‌بینی$"), predict_start)],
        states={
            PREDICT_MATCH: [CallbackQueryHandler(predict_match)],
            PREDICT_SCORE1: [MessageHandler(filters.TEXT & ~filters.COMMAND, predict_score1)],
            PREDICT_SCORE2: [MessageHandler(filters.TEXT & ~filters.COMMAND, predict_score2)],
        },
        fallbacks=[]
    ))

    app.add_handler(ConversationHandler(
        entry_points=[MessageHandler(filters.Regex("^✅ ثبت نتیجه$"), result_start)],
        states={
            RESULT_MATCH: [CallbackQueryHandler(result_match)],
            RESULT_SCORE1: [MessageHandler(filters.TEXT & ~filters.COMMAND, result_score1)],
            RESULT_SCORE2: [MessageHandler(filters.TEXT & ~filters.COMMAND, result_score2)],
        },
        fallbacks=[]
    ))

    print("Bot running...")
    app.run_polling()

if __name__ == "__main__":
    main()