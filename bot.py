import asyncio
import os
from aiogram import Bot, Dispatcher, F
from aiogram.filters import CommandStart, CommandObject
from aiogram.types import Message, CallbackQuery, ReplyKeyboardMarkup as RK, KeyboardButton as KB, InlineKeyboardMarkup as IM, InlineKeyboardButton as IB, MenuButtonWebApp, WebAppInfo
from core import *
from stars import tg as stars_router

dp = Dispatcher()
dp.include_router(stars_router)
M = ["🌍 Мои серверы","⚡ Подключение","💳 Подписка","📊 Статистика","🎁 Реферальная программа","👤 Профиль","🆘 Поддержка"]
menu = RK(keyboard=[[KB(text=t) for t in M[i:i+2]] for i in range(0, 7, 2)], resize_keyboard=True)
kb = lambda *rows: IM(inline_keyboard=[[IB(text=t, callback_data=d)] for t, d in rows])

def user(db, tg, ref=None):
    u = db.scalar(select(User).where(User.tg_id == str(tg.id))) or new_user(db, tg.full_name, ref, tg_id=str(tg.id), is_verified=True)
    u.is_verified = True
    return apply_owner_role(db, u)

async def block_guard(handler, event, data):
    m = event if isinstance(event, Message) else None
    # Уведомления об успешной оплате и команда поддержки должны проходить всегда.
    if m and (m.successful_payment or (m.text or "").startswith("/paysupport")):
        return await handler(event, data)
    with DB() as db:
        blocked = db.scalar(select(User.blocked).where(User.tg_id == str(event.from_user.id)))
    if blocked:
        return await event.answer("Аккаунт заблокирован.")
    return await handler(event, data)

dp.message.outer_middleware(block_guard)
dp.callback_query.outer_middleware(block_guard)

def status(db, u):
    return "VPN-узел не подключён. Реальное подключение пока недоступно.", None

@dp.message(CommandStart())
async def start(m: Message, command: CommandObject):
    ref = command.args
    with DB.begin() as db: user(db, m.from_user, int(ref) if ref and ref.isdigit() and len(ref) < 10 else None)
    await m.answer("SlowVPN\nЛичный кабинет и управление аккаунтом.", reply_markup=menu)

@dp.message(F.text.in_(M))
async def section(m: Message):
    i, markup = M.index(m.text), None
    with DB.begin() as db:
        u = user(db, m.from_user); p = profile(db, u)
        if i == 0:
            rows = servers(db)
            text = "Локации:\n" + "\n".join(f"{x['flag']} {x['name']} — VPN-узел не подключён" for x in rows)
            markup = None
        elif i == 1: text, markup = status(db, u)
        elif i == 2:
            text = "Подписку за звёзды можно оформить в кабинете (кнопка Open SlowVPN). Это демо: VPN не работает."
            markup = None
        elif i == 3:
            text = "Статистика VPN появится после подключения реальных VPN-узлов."
        elif i == 4: text = f"Приглашено: {p['referrals']}\nhttps://t.me/{(await m.bot.me()).username}?start={u.id}"
        elif i == 5: text = f"{u.name}\nID {u.id}, тариф {p['plan']}"
        else: text = "Поддержка: напишите владельцу бота или откройте /support."
    await m.answer(text, reply_markup=markup)

@dp.message(F.text == "/админпанель")
async def admin_panel(m: Message):
    with DB.begin() as db:
        u = user(db, m.from_user)
        if u.role != "admin":
            return await m.answer("Доступ запрещён.")
        users = db.scalars(select(User)).all()
        verified = sum(1 for x in users if x.is_verified)
        latest = db.scalars(select(AdminLog).order_by(AdminLog.id.desc()).limit(8)).all()
        report = "АДМИН-ПАНЕЛЬ\n" + f"Пользователей: {len(users)}\nПодтверждено: {verified}\n\nПоследние действия:\n" + ("\n".join(x.action for x in latest) or "Пока нет записей")
    await m.answer(report)

@dp.callback_query()
async def unavailable_action(q: CallbackQuery):
    await q.answer("Функция недоступна до подключения реального VPN-узла или оплаты.", show_alert=True)

async def main():
    init()
    bot = Bot(os.environ["BOT_TOKEN"])
    webapp_url = os.getenv("WEBAPP_URL", "").strip()
    if webapp_url.startswith("https://"):
        await bot.set_chat_menu_button(menu_button=MenuButtonWebApp(text="Open SlowVPN", web_app=WebAppInfo(url=webapp_url)))
    await dp.start_polling(bot)
if __name__ == "__main__": asyncio.run(main())
