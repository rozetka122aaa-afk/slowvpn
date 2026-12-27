"""Разовая подписка SlowVPN за Telegram Stars."""
import asyncio
import os
from datetime import timedelta

from aiogram import Bot, F, Router
from aiogram.filters import Command
from aiogram.types import LabeledPrice, Message, PreCheckoutQuery
from fastapi import HTTPException
from sqlalchemy.exc import IntegrityError

from core import DB, StarPayment, Subscription, Transaction, User, SUBSCRIPTION_DAYS, log, now, select

PRICE = int(os.getenv("STARS_PRICE", "50"))
tg = Router()


async def create_invoice(user_id: int) -> str:
    token = os.getenv("BOT_TOKEN", "")
    if not token:
        raise HTTPException(503, "Оплата не настроена")
    async with Bot(token) as bot:
        return await bot.create_invoice_link(
            title="SlowVPN — доступ на несколько дней",
            description=f"Разовая оплата за статус PRO на {SUBSCRIPTION_DAYS} дней. Автопродления нет. VPN пока не работает.",
            payload=f"sub:{user_id}",
            currency="XTR",
            prices=[LabeledPrice(label=f"{SUBSCRIPTION_DAYS} дней", amount=PRICE)],
        )


def payload_user(db, payload: str, payer_id: int):
    """Пользователь из payload, только если платит он сам."""
    kind, _, uid = payload.partition(":")
    if kind != "sub" or not uid.isdecimal():
        return None
    u = db.get(User, int(uid))
    return u if u and u.tg_id == str(payer_id) and not u.blocked else None


def precheck(payload, payer_id, currency, amount):
    with DB() as db:
        return payload_user(db, payload, payer_id) is not None and currency == "XTR" and amount == PRICE


@tg.pre_checkout_query()
async def check(q: PreCheckoutQuery):
    ok = await asyncio.to_thread(precheck, q.invoice_payload, q.from_user.id, q.currency, q.total_amount)
    await q.answer(ok=ok, error_message=None if ok else "Этот счёт не для вас или устарел. Создайте новый в кабинете.")


def find(db, charge_id):
    return db.scalar(select(StarPayment).where(StarPayment.charge_id == charge_id))


def recalc(db, user_id):
    """Срок подписки определяется максимальной датой оплаченных периодов."""
    until = [x for x in db.scalars(select(StarPayment.until).where(
        StarPayment.user_id == user_id, StarPayment.status == "paid")) if x]
    s = db.scalar(select(Subscription).where(Subscription.user_id == user_id))
    if s is None:
        s = Subscription(user_id=user_id)
        db.add(s)
    s.plan, s.expires = ("pro", max(until)) if until else ("free", None)


def activate(payer_id: int, p):
    """Записывает разовую оплату один раз и добавляет заданное число дней."""
    charge = p.telegram_payment_charge_id
    try:
        with DB.begin() as db:
            old = find(db, charge)
            if old:
                return old.status, old.until, False
            u = payload_user(db, p.invoice_payload, payer_id)
            valid = bool(u and p.currency == "XTR" and p.total_amount == PRICE)
            if valid:
                # Serialize simultaneous purchases for one account so periods cannot overwrite each other.
                u = db.scalar(select(User).where(User.id == u.id).with_for_update())
                valid = bool(u and u.tg_id == str(payer_id) and not u.blocked)
            if not valid:
                db.add(StarPayment(charge_id=charge, user_id=u.id if u else None,
                    amount=p.total_amount, currency=p.currency, payer_id=str(payer_id),
                    payload=p.invoice_payload, until=None, status="rejected"))
                return "rejected", None, True

            sub = db.scalar(select(Subscription).where(Subscription.user_id == u.id))
            base = max(now(), sub.expires if sub and sub.expires else now())
            until = base + timedelta(days=SUBSCRIPTION_DAYS)
            db.add(StarPayment(charge_id=charge, user_id=u.id, amount=p.total_amount,
                currency=p.currency, payer_id=str(payer_id), payload=p.invoice_payload,
                until=until, status="paid"))
            db.flush()
            recalc(db, u.id)
            db.add(Transaction(user_id=u.id, plan="pro", amount=p.total_amount))
    except IntegrityError:  # тот же платёж обработан параллельно
        with DB() as db:
            old = find(db, charge)
            if not old:
                raise
            return old.status, old.until, False
    return "paid", until, True


@tg.message(F.successful_payment)
async def paid(m: Message):
    p = m.successful_payment
    try:
        status, until, new = await asyncio.to_thread(activate, m.from_user.id, p)
    except Exception:
        log.exception("Платёж не записан: charge_id=%s payer=%s amount=%s payload=%s",
                      p.telegram_payment_charge_id, m.from_user.id, p.total_amount, p.invoice_payload)
        return await m.answer("Платёж получен, но не обработан. Напишите /paysupport.")
    if not new:
        return
    if status != "paid":
        log.error("Платёж отклонён: charge_id=%s", p.telegram_payment_charge_id)
        return await m.answer("Платёж получен, но не прошёл проверку. Напишите /paysupport.")
    await m.answer(f"Оплата прошла. Статус PRO активен до {until:%d.%m.%Y}.")


def is_owner(m: Message):
    return str(m.from_user.id) == os.getenv("OWNER_ID", "").strip()


@tg.message(Command("payments"))
async def payments(m: Message):
    if not is_owner(m):
        return
    with DB() as db:
        rows = db.scalars(select(StarPayment).order_by(StarPayment.id.desc()).limit(10)).all()
    await m.answer("\n\n".join(f"{r.status} {r.amount}⭐ user={r.user_id}\n{r.charge_id}" for r in rows) or "Платежей нет")


@tg.message(Command("paysupport"))
async def support(m: Message):
    contact = os.getenv("SUPPORT_CONTACT") or "администратор бота"
    await m.answer(f"Вопросы по оплате: {contact}. Подписка оформляется разово на {SUBSCRIPTION_DAYS} дней, автопродления нет.")
