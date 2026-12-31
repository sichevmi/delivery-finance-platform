"""Unit-тесты начисления процентов по накопительному счёту «Сейв».

Тестируется чистая логика ``app.modules.accounting.interest`` на сессии БД
(фикстура ``db_session``) — без Celery и брокера. Celery-таск проверяется
через ``.run()`` с подменённой фабрикой сессий.

Семантика дня: ``day`` (D) — день, ЗА который начисляются проценты; база
начисления — остаток на 00:00 следующего дня (конец дня D): все операции
дня D учтены, операции (D+1) 00:00 и позже — нет.
"""

import subprocess
import sys
from datetime import date, datetime, time, timedelta
from decimal import Decimal
from pathlib import Path

import pytest
from app.modules.accounting import interest
from app.modules.accounting.models import Account, Category, Transaction
from sqlalchemy.exc import IntegrityError

DAY = date(2026, 1, 25)
BASE = "/api/v1/accounting"


def _d(value) -> Decimal:
    return Decimal(str(value))


def _account(db, user, **kwargs):
    """ORM-счёт напрямую в БД (по умолчанию — накопительный «Сейв»)."""
    defaults = {
        "user_id": user.id,
        "name": "Сейв",
        "type": "savings",
        "currency": "RUB",
        "initial_balance": Decimal("0.00"),
    }
    defaults.update(kwargs)
    account = Account(**defaults)
    db.add(account)
    db.commit()
    db.refresh(account)
    return account


def _category(db, user, kind="expense", name=None):
    name = name or ("Продукты" if kind == "expense" else "Зарплата")
    category = Category(user_id=user.id, name=name, kind=kind)
    db.add(category)
    db.commit()
    db.refresh(category)
    return category


def _tx(db, user, account, category, amount, occurred_at):
    transaction = Transaction(
        user_id=user.id,
        account_id=account.id,
        category_id=category.id,
        kind=category.kind,
        amount=_d(amount),
        occurred_at=occurred_at,
        source="manual",
        is_system=False,
    )
    db.add(transaction)
    db.commit()
    db.refresh(transaction)
    return transaction


def _interest_tx(db):
    return db.query(Transaction).filter(Transaction.source == "interest").all()


def _conditional_savings(db, user, **kwargs):
    """Карта-«счёт-условие» + накопительный счёт с условной ставкой."""
    card = _account(db, user, name="Карта", type="card")
    defaults = {
        "interest_rate": Decimal("13"),
        "interest_rate_conditional": Decimal("16"),
        "condition_account_id": card.id,
        "condition_type": "daily_spend",
    }
    defaults.update(kwargs)
    savings = _account(db, user, name="Сейв", initial_balance=Decimal("36500.00"), **defaults)
    return card, savings


# ============================================================
# БАЗОВОЕ НАЧИСЛЕНИЕ
# ============================================================


def test_accrue_base_rate(db_session, auth_user):
    account = _account(
        db_session, auth_user, initial_balance=Decimal("36500.00"), interest_rate=Decimal("13")
    )

    result = interest.accrue_daily_interest(db_session, DAY)

    assert result == {"day": "2026-01-25", "accounts": 1, "accrued": 1, "skipped": 0}
    transactions = _interest_tx(db_session)
    assert len(transactions) == 1
    transaction = transactions[0]
    # 36500 * 13% / 365 = 13.00
    assert _d(transaction.amount) == Decimal("13.00")
    assert transaction.account_id == account.id
    assert transaction.kind == "income"
    assert transaction.source == "interest"
    assert transaction.is_system is True
    assert transaction.occurred_at == datetime(2026, 1, 25, 0, 0, 0)
    assert transaction.comment == "Начисление % за 2026-01-25 (ставка 13%)"

    category = db_session.query(Category).filter(Category.id == transaction.category_id).one()
    assert category.user_id == auth_user.id
    assert category.name == "Проценты по вкладу"
    assert category.kind == "income"
    assert category.is_system is True
    assert category.icon == "percent"
    assert category.color == "#22c55e"


def test_default_day_is_yesterday_utc(db_session, auth_user):
    _account(
        db_session, auth_user, initial_balance=Decimal("36500.00"), interest_rate=Decimal("13")
    )

    # 26-е 00:05 UTC → начисление за 25-е
    assert interest.default_day(datetime(2026, 1, 26, 0, 5)) == date(2026, 1, 25)

    expected_day = datetime.utcnow().date() - timedelta(days=1)
    result = interest.accrue_daily_interest(db_session)

    assert result["day"] == expected_day.isoformat()
    transaction = _interest_tx(db_session)[0]
    assert transaction.occurred_at == datetime.combine(expected_day, time.min)
    assert f"за {expected_day.isoformat()}" in transaction.comment


def test_format_rate_and_compute_amount():
    assert interest.format_rate(Decimal("13.000")) == "13"
    assert interest.format_rate(Decimal("13.500")) == "13.5"
    assert interest.format_rate(Decimal("100.000")) == "100"
    # 10000 * 13% / 365 = 3.5616… → 3.56
    assert interest.compute_amount(Decimal("10000.00"), Decimal("13")) == Decimal("3.56")
    # Нулевой/отрицательный баланс и нулевая ставка — 0
    assert interest.compute_amount(Decimal("0.00"), Decimal("13")) == Decimal("0.00")
    assert interest.compute_amount(Decimal("-100.00"), Decimal("13")) == Decimal("0.00")
    assert interest.compute_amount(Decimal("36500.00"), Decimal("0")) == Decimal("0.00")


def test_balance_covers_day_d_and_excludes_next_day(db_session, auth_user):
    """Запуск 26-го в 00:05: база — остаток на 00:00 26-го.

    Учтены все операции 25-го (включая 23:59:59) и более ранние,
    не учтены операции 26-го (включая ровно 00:00:00).
    """
    account = _account(
        db_session, auth_user, initial_balance=Decimal("10000.00"), interest_rate=Decimal("13")
    )
    income = _category(db_session, auth_user, kind="income")
    expense = _category(db_session, auth_user, kind="expense")

    # 24-е — раньше дня D, входит
    _tx(db_session, auth_user, account, expense, "100.00", datetime(2026, 1, 24, 12, 0, 0))
    # 25-е — день D, входит (начало и самый конец дня)
    _tx(db_session, auth_user, account, income, "1000.00", datetime(2026, 1, 25, 0, 0, 0))
    _tx(db_session, auth_user, account, expense, "500.00", datetime(2026, 1, 25, 23, 59, 59))
    # 26-е 00:00 — следующий день, НЕ входит
    _tx(db_session, auth_user, account, income, "5000.00", datetime(2026, 1, 26, 0, 0, 0))
    _tx(db_session, auth_user, account, expense, "50.00", datetime(2026, 1, 26, 0, 5, 0))

    balance = interest.balance_for_day(db_session, account, DAY)
    assert _d(balance) == Decimal("10400.00")  # 10000 - 100 + 1000 - 500

    result = interest.accrue_daily_interest(db_session, DAY)
    assert result["accrued"] == 1
    transaction = _interest_tx(db_session)[0]
    # 10400 * 13% / 365 = 3.7041… → 3.70
    assert _d(transaction.amount) == Decimal("3.70")
    # Начисление датируется днём, ЗА который начислено
    assert transaction.occurred_at == datetime(2026, 1, 25, 0, 0, 0)

    # Остаток на 00:00 27-го (база для 26-го) включает операции 26-го
    # и само начисление за 25-е: 10400 + 5000 - 50 + 3.70 = 15353.70
    assert _d(interest.balance_for_day(db_session, account, date(2026, 1, 26))) == Decimal(
        "15353.70"
    )


def test_credit_disbursement_is_not_in_balance(db_session, auth_user):
    """Выдача кредита на накопительный счёт не увеличивает базу начисления.

    ``income`` с ``source='credit_disbursement'`` — не деньги пользователя
    (ушли в банк как первый взнос), поэтому в остаток и базу процентов
    не входит.
    """
    account = _account(
        db_session, auth_user, initial_balance=Decimal("10000.00"), interest_rate=Decimal("13")
    )
    income = _category(db_session, auth_user, kind="income")
    db_session.add(
        Transaction(
            user_id=auth_user.id,
            account_id=account.id,
            category_id=income.id,
            kind="income",
            amount=Decimal("100000.00"),
            occurred_at=datetime(2026, 1, 25, 12, 0, 0),
            source="credit_disbursement",
            is_system=True,
        )
    )
    db_session.commit()

    assert _d(interest.balance_for_day(db_session, account, DAY)) == Decimal("10000.00")
    # Обычный доход по-прежнему входит в остаток
    _tx(db_session, auth_user, account, income, "500.00", datetime(2026, 1, 25, 13, 0, 0))
    assert _d(interest.balance_for_day(db_session, account, DAY)) == Decimal("10500.00")


def test_interest_is_capitalized_next_day(db_session, auth_user):
    """Начисление за D входит в базу для D+1 (ежедневная капитализация)."""
    _account(
        db_session, auth_user, initial_balance=Decimal("73000.00"), interest_rate=Decimal("13")
    )

    first = interest.accrue_daily_interest(db_session, DAY)
    assert first["accrued"] == 1
    # 73000 * 13% / 365 = 26.00
    assert _d(_interest_tx(db_session)[0].amount) == Decimal("26.00")

    second = interest.accrue_daily_interest(db_session, date(2026, 1, 26))
    assert second["accrued"] == 1
    amounts = sorted(_d(t.amount) for t in _interest_tx(db_session))
    # База 26-го: 73000 + 26.00 = 73026 → 73026 * 13% / 365 = 26.0092… → 26.01
    assert amounts == [Decimal("26.00"), Decimal("26.01")]


# ============================================================
# ПРОМО-СТАВКА
# ============================================================


@pytest.mark.parametrize(
    "promo, promo_until, expected_rate, expected_mode",
    [
        ("20", date(2026, 1, 25), "20", "promo"),  # действует по дату включительно
        ("20", date(2026, 1, 26), "20", "promo"),  # срок ещё не истёк
        ("20", date(2026, 1, 24), "13", "base"),  # промо истекло
        (None, date(2026, 2, 1), "13", "base"),  # нет промо-ставки
        ("20", None, "13", "base"),  # нет срока действия промо
    ],
)
def test_promo_rate(db_session, auth_user, promo, promo_until, expected_rate, expected_mode):
    account = _account(
        db_session,
        auth_user,
        initial_balance=Decimal("36500.00"),
        interest_rate=Decimal("13"),
        interest_rate_promo=Decimal(promo) if promo is not None else None,
        promo_until=promo_until,
    )

    rate, mode = interest.effective_rate(db_session, account, DAY)
    assert mode == expected_mode
    assert rate == Decimal(expected_rate)

    result = interest.accrue_daily_interest(db_session, DAY)
    assert result["accrued"] == 1
    transaction = _interest_tx(db_session)[0]
    # 36500 * 13% / 365 = 13.00; 36500 * 20% / 365 = 20.00
    expected_amount = Decimal("20.00") if expected_mode == "promo" else Decimal("13.00")
    assert _d(transaction.amount) == expected_amount
    assert f"(ставка {expected_rate}%)" in transaction.comment


# ============================================================
# УСЛОВНАЯ СТАВКА
# ============================================================


def test_conditional_rate_applies_with_expense_on_condition_account(db_session, auth_user):
    card, savings = _conditional_savings(db_session, auth_user)
    expense = _category(db_session, auth_user, kind="expense")
    _tx(db_session, auth_user, card, expense, "1000.00", datetime(2026, 1, 25, 12, 0, 0))

    assert interest.effective_rate(db_session, savings, DAY) == (Decimal("16"), "conditional")

    result = interest.accrue_daily_interest(db_session, DAY)
    assert result["accrued"] == 1
    transaction = _interest_tx(db_session)[0]
    assert _d(transaction.amount) == Decimal("16.00")  # 36500 * 16% / 365
    assert transaction.comment == "Начисление % за 2026-01-25 (ставка 16%)"


def test_conditional_rate_requires_expense_on_the_day(db_session, auth_user):
    card, savings = _conditional_savings(db_session, auth_user)
    expense = _category(db_session, auth_user, kind="expense")
    income = _category(db_session, auth_user, kind="income")
    other = _account(db_session, auth_user, name="Другая карта", type="card")

    # Расходы не в тот день (24-е и ровно 26-е 00:00) — не считаются
    _tx(db_session, auth_user, card, expense, "1000.00", datetime(2026, 1, 24, 12, 0, 0))
    _tx(db_session, auth_user, card, expense, "1000.00", datetime(2026, 1, 26, 0, 0, 0))
    # Доход на счёте-условии — не расход
    _tx(db_session, auth_user, card, income, "1000.00", datetime(2026, 1, 25, 12, 0, 0))
    # Расход на другом счёте — не считается
    _tx(db_session, auth_user, other, expense, "1000.00", datetime(2026, 1, 25, 12, 0, 0))

    assert interest.effective_rate(db_session, savings, DAY) == (Decimal("13"), "base")

    result = interest.accrue_daily_interest(db_session, DAY)
    assert result["accrued"] == 1
    assert _d(_interest_tx(db_session)[0].amount) == Decimal("13.00")


def test_conditional_rate_without_condition_account_falls_back_to_base(db_session, auth_user):
    card, savings = _conditional_savings(db_session, auth_user)
    expense = _category(db_session, auth_user, kind="expense")
    _tx(db_session, auth_user, card, expense, "1000.00", datetime(2026, 1, 25, 12, 0, 0))

    # Ссылка на счёт-условие снята — условие не может быть выполнено
    savings.condition_account_id = None
    db_session.commit()

    rate, mode = interest.effective_rate(db_session, savings, DAY)
    assert (rate, mode) == (Decimal("13"), "base")


def test_conditional_amount_threshold(db_session, auth_user):
    card, savings = _conditional_savings(db_session, auth_user, condition_amount=Decimal("5000"))
    expense = _category(db_session, auth_user, kind="expense")

    # 4999.99 < 5000 — условие не выполнено
    _tx(db_session, auth_user, card, expense, "4999.99", datetime(2026, 1, 25, 12, 0, 0))
    assert interest.effective_rate(db_session, savings, DAY)[1] == "base"

    # +0.01 → ровно 5000 — условие выполнено
    _tx(db_session, auth_user, card, expense, "0.01", datetime(2026, 1, 25, 13, 0, 0))
    assert interest.effective_rate(db_session, savings, DAY)[1] == "conditional"


def test_promo_has_priority_over_conditional(db_session, auth_user):
    card, savings = _conditional_savings(
        db_session, auth_user, interest_rate_promo=Decimal("20"), promo_until=DAY
    )
    expense = _category(db_session, auth_user, kind="expense")
    _tx(db_session, auth_user, card, expense, "1000.00", datetime(2026, 1, 25, 12, 0, 0))

    rate, mode = interest.effective_rate(db_session, savings, DAY)
    assert (rate, mode) == (Decimal("20"), "promo")

    # Промо истекло на следующий день, расход за 26-е есть → условная ставка
    _tx(db_session, auth_user, card, expense, "1000.00", datetime(2026, 1, 26, 12, 0, 0))
    rate, mode = interest.effective_rate(db_session, savings, date(2026, 1, 26))
    assert (rate, mode) == (Decimal("16"), "conditional")


# ============================================================
# ПРОПУСКИ И ИДЕМПОТЕНТНОСТЬ
# ============================================================


def test_skips_non_savings_accounts(db_session, auth_user):
    _account(
        db_session,
        auth_user,
        name="Карта",
        type="card",
        initial_balance=Decimal("36500.00"),
        interest_rate=Decimal("13"),
    )
    _account(
        db_session,
        auth_user,
        name="Наличные",
        type="cash",
        initial_balance=Decimal("36500.00"),
        interest_rate=Decimal("13"),
    )

    result = interest.accrue_daily_interest(db_session, DAY)
    assert result["accounts"] == 0
    assert result["accrued"] == 0
    assert _interest_tx(db_session) == []


def test_skips_savings_without_rate(db_session, auth_user):
    _account(db_session, auth_user, initial_balance=Decimal("36500.00"))

    result = interest.accrue_daily_interest(db_session, DAY)
    assert result == {"day": "2026-01-25", "accounts": 1, "accrued": 0, "skipped": 1}
    assert _interest_tx(db_session) == []


def test_skips_zero_rate_zero_balance_and_negative_balance(db_session, auth_user):
    _account(
        db_session,
        auth_user,
        name="Нулевая ставка",
        initial_balance=Decimal("36500.00"),
        interest_rate=Decimal("0"),
    )
    _account(
        db_session,
        auth_user,
        name="Пустой счёт",
        initial_balance=Decimal("0.00"),
        interest_rate=Decimal("13"),
    )
    _account(
        db_session,
        auth_user,
        name="Отрицательный",
        initial_balance=Decimal("-100.00"),
        interest_rate=Decimal("13"),
    )

    result = interest.accrue_daily_interest(db_session, DAY)
    assert result["accrued"] == 0
    assert _interest_tx(db_session) == []


def test_skips_amount_below_penny(db_session, auth_user):
    # 1.00 * 13% / 365 = 0.0003… — меньше копейки
    _account(db_session, auth_user, initial_balance=Decimal("1.00"), interest_rate=Decimal("13"))

    result = interest.accrue_daily_interest(db_session, DAY)
    assert result["accrued"] == 0
    assert _interest_tx(db_session) == []


def test_skips_archived_savings(db_session, auth_user):
    _account(
        db_session,
        auth_user,
        initial_balance=Decimal("36500.00"),
        interest_rate=Decimal("13"),
        is_archived=True,
    )

    result = interest.accrue_daily_interest(db_session, DAY)
    assert result["accounts"] == 0
    assert _interest_tx(db_session) == []


def test_idempotent_accrual(db_session, auth_user):
    _account(
        db_session, auth_user, initial_balance=Decimal("36500.00"), interest_rate=Decimal("13")
    )

    first = interest.accrue_daily_interest(db_session, DAY)
    second = interest.accrue_daily_interest(db_session, DAY)

    assert first["accrued"] == 1
    assert second == {"day": "2026-01-25", "accounts": 1, "accrued": 0, "skipped": 1}
    assert len(_interest_tx(db_session)) == 1


def test_interest_unique_index_blocks_duplicate(db_session, auth_user):
    """Уникальный частичный индекс: второе начисление за тот же день невозможно."""
    account = _account(
        db_session, auth_user, initial_balance=Decimal("36500.00"), interest_rate=Decimal("13")
    )
    assert interest.accrue_daily_interest(db_session, DAY)["accrued"] == 1
    first = _interest_tx(db_session)[0]

    duplicate = Transaction(
        user_id=auth_user.id,
        account_id=account.id,
        category_id=first.category_id,
        kind="income",
        amount=Decimal("13.00"),
        occurred_at=first.occurred_at,
        comment=first.comment,
        source="interest",
        is_system=True,
    )
    db_session.add(duplicate)
    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()

    assert len(_interest_tx(db_session)) == 1


def test_concurrent_duplicate_is_skipped(db_session, auth_user, monkeypatch):
    """Гонка: начисление за D уже вставил параллельный запуск — дубль не создаётся.

    Имитируем худший сценарий (две реплики воркера / beat + ручной пересчёт):
    проверка ``interest_exists`` (до вставки) возвращает False, но строка за D
    в БД уже есть. Уникальный индекс отсекает вставку, счёт считается
    пропущенным, второй строки не появляется.
    """
    _account(
        db_session, auth_user, initial_balance=Decimal("36500.00"), interest_rate=Decimal("13")
    )
    assert interest.accrue_daily_interest(db_session, DAY)["accrued"] == 1

    monkeypatch.setattr(interest, "interest_exists", lambda db, account, day: False)

    result = interest.accrue_daily_interest(db_session, DAY)

    assert result == {"day": "2026-01-25", "accounts": 1, "accrued": 0, "skipped": 1}
    assert len(_interest_tx(db_session)) == 1


def test_day_lock_key_is_stable_per_day():
    """Ключ advisory-лока: один и тот же для дня, разный для разных дней."""
    from datetime import date as _date

    assert interest.day_lock_key(DAY) == interest.day_lock_key(_date(2026, 1, 25))
    assert interest.day_lock_key(DAY) != interest.day_lock_key(_date(2026, 1, 26))


def test_accrual_is_per_user(db_session, auth_user, second_user):
    _account(
        db_session,
        auth_user,
        name="Сейв 1",
        initial_balance=Decimal("36500.00"),
        interest_rate=Decimal("13"),
    )
    _account(
        db_session,
        second_user,
        name="Сейв 2",
        initial_balance=Decimal("73000.00"),
        interest_rate=Decimal("13"),
    )

    result = interest.accrue_daily_interest(db_session, DAY)
    assert result["accrued"] == 2

    transactions = _interest_tx(db_session)
    assert {t.user_id for t in transactions} == {auth_user.id, second_user.id}
    categories = db_session.query(Category).filter(Category.is_system.is_(True)).all()
    assert {c.user_id for c in categories} == {auth_user.id, second_user.id}


# ============================================================
# CELERY
# ============================================================


def test_celery_beat_schedule_and_task_registration():
    from app.core.celery_app import celery_app
    from app.modules.accounting import tasks as _tasks  # noqa: F401 (регистрация таска)

    entry = celery_app.conf.beat_schedule["accounting-accrue-daily-interest"]
    assert entry["task"] == "accounting.accrue_daily_interest"
    assert "accounting.accrue_daily_interest" in celery_app.tasks
    assert celery_app.conf.timezone == "UTC"
    # Ежедневно в 00:05 UTC
    assert set(entry["schedule"].hour) == {0}
    assert set(entry["schedule"].minute) == {5}


def test_worker_import_order_registers_users_table():
    """Воркер импортирует только accounting — ``users`` должен попасть в metadata.

    Иначе FK ``acc_*.user_id`` → ``users.id`` не резолвится и первый же
    flush/commit падает с ``NoReferencedTableError: could not find table 'users'``.
    Проверяем в отдельном интерпретаторе (как в celery_worker, без app.main).
    """
    code = (
        "from app.core.database import Base\n"
        "import app.modules.accounting.tasks  # noqa: F401\n"
        "missing = [\n"
        "    name\n"
        "    for name in ('users', 'accounting.acc_accounts', 'accounting.acc_transactions')\n"
        "    if name not in Base.metadata.tables\n"
        "]\n"
        "assert not missing, missing\n"
        "print('OK')\n"
    )
    result = subprocess.run(
        [sys.executable, "-c", code],
        cwd=Path(__file__).resolve().parents[1],
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stderr
    assert "OK" in result.stdout


def test_celery_task_accrues_interest(db_session, auth_user, monkeypatch):
    """Таск — тонкая обёртка: вызывает ``accrue_daily_interest`` со своей сессией."""
    from app.modules.accounting import tasks
    from sqlalchemy.orm import sessionmaker

    _account(
        db_session, auth_user, initial_balance=Decimal("36500.00"), interest_rate=Decimal("13")
    )
    monkeypatch.setattr(tasks, "SessionLocal", sessionmaker(bind=db_session.get_bind()))

    result = tasks.accrue_daily_interest_task.run("2026-01-25")
    assert result == {"day": "2026-01-25", "accounts": 1, "accrued": 1, "skipped": 0}

    db_session.expire_all()
    transactions = _interest_tx(db_session)
    assert len(transactions) == 1
    assert _d(transactions[0].amount) == Decimal("13.00")


# ============================================================
# API: НАЧИСЛЕНИЕ РЕДАКТИРУЕМО
# ============================================================


def test_accrued_interest_is_editable_via_api(client, auth_headers, db_session, auth_user):
    created = client.post(
        f"{BASE}/accounts",
        json={
            "name": "Сейв",
            "type": "savings",
            "initialBalance": "36500.00",
            "interestRate": "13",
        },
        headers=auth_headers,
    )
    assert created.status_code == 201, created.text

    assert interest.accrue_daily_interest(db_session, DAY)["accrued"] == 1

    listed = client.get(f"{BASE}/transactions", params={"source": "interest"}, headers=auth_headers)
    assert listed.status_code == 200, listed.text
    items = listed.json()["items"]
    assert len(items) == 1
    transaction = items[0]
    assert transaction["source"] == "interest"
    assert transaction["isSystem"] is True
    assert _d(transaction["amount"]) == Decimal("13.00")
    assert transaction["occurredAt"].startswith("2026-01-25T00:00:00")
    assert transaction["comment"] == "Начисление % за 2026-01-25 (ставка 13%)"

    # Ручных операций нет — фильтр source=manual пуст
    manual = client.get(f"{BASE}/transactions", params={"source": "manual"}, headers=auth_headers)
    assert manual.json()["items"] == []

    # Системная категория «Проценты по вкладу» появилась в списке категорий
    categories = client.get(f"{BASE}/categories", params={"kind": "income"}, headers=auth_headers)
    system = [c for c in categories.json() if c["isSystem"]]
    assert len(system) == 1
    assert system[0]["name"] == "Проценты по вкладу"
    assert system[0]["icon"] == "percent"

    # Начисление редактируемо (is_system — только пометка «%»)
    patched = client.patch(
        f"{BASE}/transactions/{transaction['id']}",
        json={"amount": "99.99", "comment": "Поправил вручную"},
        headers=auth_headers,
    )
    assert patched.status_code == 200, patched.text
    body = patched.json()
    assert _d(body["amount"]) == Decimal("99.99")
    assert body["comment"] == "Поправил вручную"
    assert body["source"] == "interest"
    assert body["isSystem"] is True

    # И удаляемо
    deleted = client.delete(f"{BASE}/transactions/{transaction['id']}", headers=auth_headers)
    assert deleted.status_code == 204


def test_interest_date_collision_returns_409(client, auth_headers, db_session):
    """Перенос начисления на день, где оно уже есть, — 409, а не 500."""
    created = client.post(
        f"{BASE}/accounts",
        json={
            "name": "Сейв",
            "type": "savings",
            "initialBalance": "36500.00",
            "interestRate": "13",
        },
        headers=auth_headers,
    )
    assert created.status_code == 201, created.text

    assert interest.accrue_daily_interest(db_session, date(2026, 1, 25))["accrued"] == 1
    assert interest.accrue_daily_interest(db_session, date(2026, 1, 26))["accrued"] == 1

    items = client.get(
        f"{BASE}/transactions", params={"source": "interest"}, headers=auth_headers
    ).json()["items"]
    assert len(items) == 2
    first_day = next(item for item in items if item["occurredAt"].startswith("2026-01-25"))

    conflict = client.patch(
        f"{BASE}/transactions/{first_day['id']}",
        json={"occurredAt": "2026-01-26T00:00:00"},
        headers=auth_headers,
    )
    assert conflict.status_code == 409, conflict.text

    # Начисления не пострадали: по одному за каждый день
    remaining = client.get(
        f"{BASE}/transactions", params={"source": "interest"}, headers=auth_headers
    ).json()["items"]
    assert len(remaining) == 2
    days = sorted(item["occurredAt"][:10] for item in remaining)
    assert days == ["2026-01-25", "2026-01-26"]
