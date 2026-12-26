import asyncio, os
from aiogram import Bot, Dispatcher, F
from aiogram.filters import CommandStart, CommandObject
from aiogram.types import Message, CallbackQuery, ReplyKeyboardMarkup as RK, KeyboardButton as KB, InlineKeyboardMarkup as IM, InlineKeyboardButton as IB, MenuButtonWebApp, WebAppInfo
from core import *

dp = Dispatcher()
M = ["🌍 Мои серверы","⚡ Подключение","💳 Подписка","📊 Статистика","🎁 Реферальная программа","👤 Профиль","🆘 Поддержка"]
menu = RK(keyboard=[[KB(text=t) for t in M[i:i+2]] for i in range(0, 7, 2)], resize_keyboard=True)
kb = lambda *rows: IM(inline_keyboard=[[IB(text=t, callback_data=d)] for t, d in rows])

def user(db, tg, ref=None):
    u = db.scalar(select(User).where(User.tg_id == str(tg.id))) or new_user(db, tg.full_name, ref, tg_id=str(tg.id))
    return apply_owner_role(db, u)

def status(db, u):
    a = active(db, u)
    if not a: return "DEMO MODE\n⚪ Отключено", kb(("🎲 Server Roulette", "c:roulette"), ("🐌 Ultra Slow", "s:roulette"))
    v = view(db, a)
    return (f"DEMO MODE\n{v['status']}: {v['server']}\nПинг {v['ping']} мс\n⏱ {v['seconds']} с",
            kb(("🔄 Обновить", "r"), ("Отключить", "d"), ("Ping Boost: сделать хуже", "b")))

@dp.message(CommandStart())
async def start(m: Message, command: CommandObject):
    ref = command.args
    with DB.begin() as db: user(db, m.from_user, int(ref) if ref and ref.isdigit() and len(ref) < 10 else None)
    await m.answer("SlowVPN (DEMO)\nYour connection. Our problem.", reply_markup=menu)

@dp.message(F.text.in_(M))
async def section(m: Message):
    i, markup = M.index(m.text), None
    with DB.begin() as db:
        u = user(db, m.from_user); p = profile(db, u)
        if i == 0:
            rows = servers(db)
            text = "DEMO-серверы\n" + "\n".join(f"{s['flag']} {s['name']}: {s['ping']} мс, {s['load']}%, {'online' if s['online'] else 'offline'}" for s in rows)
            markup = kb(*[(f"Подключить {s['flag']}", f"c:{s['code']}") for s in rows])
        elif i == 1: text, markup = status(db, u)
        elif i == 2:
            text = f"Тариф: {p['plan']} до {p['expires'] or '∞'}\nОперации:\n" + "\n".join(f"{o['date']} {o['plan']} ${o['amount']} (демо)" for o in p['operations'][:5])
            markup = kb(*[(f"{k.upper()} ${v['price']} (демо)", f"p:{k}") for k, v in PLANS.items()])
        elif i == 3:
            text = f"Сессий: {p['count']}\nВремя: {p['time']} с\nDEMO-трафик: {p['used']}/{p['limit']} МБ\n" + "\n".join(f"{h['date']} {h['server']} {h['seconds']} с" for h in p['history'][:5])
        elif i == 4: text = f"Приглашено: {p['referrals']}\nhttps://t.me/{(await m.bot.me()).username}?start={u.id}"
        elif i == 5: text = f"{u.name}\nID {u.id}, тариф {p['plan']}"
        else: text = "Поддержка получила бы ваше обращение, но это демо. Our problem."
    await m.answer(text, reply_markup=markup)

@dp.callback_query()
async def click(q: CallbackQuery):
    action, _, arg = q.data.partition(":")
    try:
        with DB.begin() as db:
            u = user(db, q.from_user)
            if action in ("c", "s"): connect(db, u, arg, slow=action == "s")
            elif action == "d": disconnect(db, u)
            elif action == "p": buy(db, u, arg)
            elif action == "b":
                if plan_of(db, u)[0] == "free": raise Err("Ping Boost доступен с Pro")
                a = active(db, u)
                if not a: raise Err("Сначала подключитесь")
                a.boost = True
    except Err as e: return await q.answer(str(e), show_alert=True)
    await q.answer("DEMO")
    if action == "d":
        await q.message.edit_text("DEMO MODE\nDisconnecting…"); await asyncio.sleep(1.5)
    with DB.begin() as db:
        u = user(db, q.from_user); text, markup = status(db, u); a = active(db, u)
        wait = view(db, a)["wait"] if a else 0
    msg = await q.message.answer(text, reply_markup=markup) if action != "d" else await q.message.edit_text(text, reply_markup=markup)
    if action in ("c", "s"):
        await asyncio.sleep(wait + .2)
        with DB.begin() as db: text, markup = status(db, user(db, q.from_user))
        if text != msg.text: await msg.edit_text(text, reply_markup=markup)

async def main():
    init()
    bot = Bot(os.environ["BOT_TOKEN"])
    webapp_url = os.getenv("WEBAPP_URL", "").strip()
    if webapp_url.startswith("https://"):
        await bot.set_chat_menu_button(menu_button=MenuButtonWebApp(text="Open SlowVPN", web_app=WebAppInfo(url=webapp_url)))
    await dp.start_polling(bot)
if __name__ == "__main__": asyncio.run(main())
