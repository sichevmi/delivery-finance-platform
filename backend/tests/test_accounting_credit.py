"""Тесты «Кредита»: чистая логика графика (аннуитет / дифференцированный)."""

from datetime import date
from decimal import Decimal

import pytest
from app.modules.accounting import credit

FIRST = date(2026, 2, 1)


def _d(value) -> Decimal:
    return Decimal(str(value))


# ============================================================
# СТАВКА И АННУИТЕТ
# ============================================================


def test_monthly_rate_from_annual_percent():
    assert credit.monthly_rate("12") == Decimal("0.01")
    assert credit.monthly_rate("6") == Decimal("0.005")
    # Почти нулевая ставка (0.01% годовых) — не ноль
    assert credit.monthly_rate("0.01") > credit.ZERO_RATE_EPS


def test_annuity_payment_standard():
    # 100 000 под 12% на 12 месяцев
    assert credit.annuity_payment("100000", "12", 12) == Decimal("8884.88")


def test_annuity_payment_zero_rate_fallback():
    # Ставка 0 → ровно S / n (защита от деления на ~0)
    assert credit.annuity_payment("120000", "0", 12) == Decimal("10000.00")
    assert credit.annuity_payment("100000", "0", 3) == Decimal("33333.33")


def test_annuity_payment_near_zero_rate_uses_formula():
    # 0.01% годовых — формула работает, платёж чуть больше S / n
    assert credit.annuity_payment("100000", "0.01", 12) == Decimal("8333.78")


def test_annuity_payment_degenerate_inputs():
    assert credit.annuity_payment("100000", "12", 0) == Decimal("0.00")
    assert credit.annuity_payment("0", "12", 12) == Decimal("0.00")


# ============================================================
# ДАТЫ ПЛАТЕЖЕЙ
# ============================================================


def test_add_months_clamps_day_to_month_end():
    assert credit.add_months(date(2026, 1, 31), 1) == date(2026, 2, 28)
    assert credit.add_months(date(2028, 1, 31), 1) == date(2028, 2, 29)
    assert credit.add_months(date(2026, 12, 1), 1) == date(2027, 1, 1)
    assert credit.add_months(date(2026, 3, 15), 12) == date(2027, 3, 15)


def test_payment_dates_keep_first_date_day():
    dates = credit.payment_dates(date(2026, 2, 1), 3)
    assert dates == [date(2026, 2, 1), date(2026, 3, 1), date(2026, 4, 1)]
    # Дата первого платежа вводится вручную — 15-е сохраняется
    dates = credit.payment_dates(date(2026, 1, 15), 2)
    assert dates == [date(2026, 1, 15), date(2026, 2, 15)]
    assert credit.payment_dates(date(2026, 2, 1), 0) == []


def test_validate_params():
    credit.validate_params(12, credit.ANNUITY)
    credit.validate_params(credit.MAX_TERM_MONTHS, credit.DIFFERENTIATED)
    with pytest.raises(ValueError):
        credit.validate_params(0, credit.ANNUITY)
    with pytest.raises(ValueError):
        credit.validate_params(credit.MAX_TERM_MONTHS + 1, credit.ANNUITY)
    with pytest.raises(ValueError):
        credit.validate_params(12, "bullet")


# ============================================================
# ГРАФИК: АННУИТЕТ
# ============================================================


def _annuity_rows():
    return credit.build_schedule("100000", "12", 12, FIRST, credit.ANNUITY)


def test_annuity_schedule_structure():
    rows = _annuity_rows()
    assert len(rows) == 12
    assert [row["index"] for row in rows] == list(range(1, 13))
    assert rows[0]["due_date"] == date(2026, 2, 1)
    assert rows[-1]["due_date"] == date(2027, 1, 1)
    # Первый платёж — ровно аннуитет, последний — корректировка «хвоста»
    assert rows[0]["amount"] == Decimal("8884.88")
    assert rows[0]["interest"] == Decimal("1000.00")
    assert rows[0]["principal"] == Decimal("7884.88")
    assert rows[0]["balance_after"] == Decimal("92115.12")
    assert rows[-1]["amount"] == Decimal("8884.85")
    assert rows[-1]["principal"] == Decimal("8796.88")
    assert rows[-1]["balance_after"] == Decimal("0.00")


def test_annuity_schedule_closes_debt_exactly():
    rows = _annuity_rows()
    # Сумма основного долга равна сумме кредита (хвост копеек — в последний платёж)
    assert sum(row["principal"] for row in rows) == Decimal("100000.00")
    assert rows[-1]["balance_after"] == Decimal("0.00")
    # Каждая строка: платёж = долг + проценты
    for row in rows:
        assert row["amount"] == row["principal"] + row["interest"]


def test_annuity_schedule_totals():
    rows = _annuity_rows()
    summary = credit.totals(rows)
    assert summary["monthly_payment"] == Decimal("8884.88")
    assert summary["total_interest"] == Decimal("6618.53")
    assert summary["total_payment"] == Decimal("106618.53")
    assert credit.totals([]) == {
        "monthly_payment": Decimal("0.00"),
        "total_interest": Decimal("0.00"),
        "total_payment": Decimal("0.00"),
    }


def test_annuity_schedule_zero_rate():
    rows = credit.build_schedule("120000", "0", 12, FIRST, credit.ANNUITY)
    assert len(rows) == 12
    assert [row["amount"] for row in rows] == [Decimal("10000.00")] * 12
    assert [row["interest"] for row in rows] == [Decimal("0.00")] * 12
    assert sum(row["principal"] for row in rows) == Decimal("120000.00")


def test_annuity_schedule_near_zero_rate():
    rows = credit.build_schedule("100000", "0.01", 12, FIRST, credit.ANNUITY)
    summary = credit.totals(rows)
    assert summary["monthly_payment"] == Decimal("8333.78")
    # Почти нулевые, но не нулевые проценты
    assert summary["total_interest"] == Decimal("5.43")
    assert sum(row["principal"] for row in rows) == Decimal("100000.00")


# ============================================================
# ГРАФИК: ДИФФЕРЕНЦИРОВАННЫЙ
# ============================================================


def _diff_rows():
    return credit.build_schedule("100000", "12", 4, FIRST, credit.DIFFERENTIATED)


def test_differentiated_schedule_structure():
    rows = _diff_rows()
    assert len(rows) == 4
    # Основной долг делится равными долями, проценты убывают на остаток
    assert [row["principal"] for row in rows] == [Decimal("25000.00")] * 4
    assert [row["interest"] for row in rows] == [
        Decimal("1000.00"),
        Decimal("750.00"),
        Decimal("500.00"),
        Decimal("250.00"),
    ]
    # 100 000 → 26 000, 75 000 → 25 750, 50 000 → 25 500, 25 000 → 25 250
    assert [row["amount"] for row in rows] == [
        Decimal("26000.00"),
        Decimal("25750.00"),
        Decimal("25500.00"),
        Decimal("25250.00"),
    ]
    assert [row["balance_after"] for row in rows] == [
        Decimal("75000.00"),
        Decimal("50000.00"),
        Decimal("25000.00"),
        Decimal("0.00"),
    ]
    assert [row["due_date"] for row in rows] == [
        date(2026, 2, 1),
        date(2026, 3, 1),
        date(2026, 4, 1),
        date(2026, 5, 1),
    ]


def test_differentiated_schedule_totals():
    summary = credit.totals(_diff_rows())
    assert summary["monthly_payment"] == Decimal("26000.00")
    assert summary["total_interest"] == Decimal("2500.00")
    assert summary["total_payment"] == Decimal("102500.00")


def test_differentiated_schedule_closes_debt_and_hides_penny_tail():
    # 100 000 на 3 месяца: доля 33333.33, «хвост» копейки — в последний платёж
    rows = credit.build_schedule("100000", "12", 3, FIRST, credit.DIFFERENTIATED)
    assert [row["principal"] for row in rows] == [
        Decimal("33333.33"),
        Decimal("33333.33"),
        Decimal("33333.34"),
    ]
    assert sum(row["principal"] for row in rows) == Decimal("100000.00")
    assert rows[-1]["balance_after"] == Decimal("0.00")


def test_differentiated_schedule_zero_rate():
    rows = credit.build_schedule("120000", "0", 12, FIRST, credit.DIFFERENTIATED)
    assert len(rows) == 12
    assert [row["amount"] for row in rows] == [Decimal("10000.00")] * 12
    assert [row["interest"] for row in rows] == [Decimal("0.00")] * 12


def test_build_schedule_rejects_bad_params():
    with pytest.raises(ValueError):
        credit.build_schedule("100000", "12", 12, FIRST, "bullet")
    with pytest.raises(ValueError):
        credit.build_schedule("100000", "12", 0, FIRST, credit.ANNUITY)
    # Нулевая сумма кредита — пустой график, не ошибка
    assert credit.build_schedule("0", "12", 12, FIRST, credit.ANNUITY) == []


# ============================================================
# ПРЕДПРОСМОТР
# ============================================================


def test_preview_returns_schedule_and_totals():
    data = credit.preview("50000", "15", 2, FIRST)
    assert data["amount"] == Decimal("50000.00")
    assert data["interest_rate"] == Decimal("15")
    assert data["term_months"] == 2
    assert data["payment_type"] == credit.ANNUITY
    assert data["first_payment_date"] == FIRST
    assert data["monthly_payment"] == Decimal("25469.72")
    assert data["total_interest"] == Decimal("939.44")
    assert data["total_payment"] == Decimal("50939.44")
    assert len(data["schedule"]) == 2
    assert data["schedule"][0]["interest"] == Decimal("625.00")
    assert data["schedule"][-1]["balance_after"] == Decimal("0.00")


def test_preview_differentiated():
    data = credit.preview("100000", "12", 4, FIRST, credit.DIFFERENTIATED)
    assert data["payment_type"] == credit.DIFFERENTIATED
    assert data["monthly_payment"] == Decimal("26000.00")
    assert data["total_interest"] == Decimal("2500.00")


# ============================================================
# ДОСРОЧНОЕ ПОГАШЕНИЕ
# ============================================================


def test_validate_strategy():
    credit.validate_strategy(credit.STRATEGY_PAYMENT)
    credit.validate_strategy(credit.STRATEGY_TERM)
    with pytest.raises(ValueError):
        credit.validate_strategy("bullet")


def test_pending_principal_sums_unpaid_rows():
    rows = _annuity_rows()
    assert credit.pending_principal(rows) == Decimal("100000.00")
    assert credit.pending_principal(rows[:3]) == Decimal("23891.98")
    assert credit.pending_principal([]) == Decimal("0.00")


def test_rebuild_pending_annuity_keeps_dates_and_reduces_payment():
    rows = _annuity_rows()
    pending = rows[3:]  # осталось 9 платежей
    rebuilt = credit.rebuild_pending(pending, "10000", "12", credit.ANNUITY)
    assert len(rebuilt) == 9
    # Даты сохранены
    assert [row["due_date"] for row in rebuilt] == [row["due_date"] for row in pending]
    # Остаток уменьшился на сумму досрочки и закрывается полностью
    assert sum(row["principal"] for row in rebuilt) == Decimal("66108.02")
    assert rebuilt[-1]["balance_after"] == Decimal("0.00")
    # Платёж стал меньше исходного (8 884.88)
    assert rebuilt[0]["amount"] < Decimal("8884.88")
    assert rebuilt[0]["amount"] == Decimal("7717.47")
    assert rebuilt[0]["interest"] == Decimal("661.08")
    assert credit.totals(rebuilt)["total_interest"] < credit.totals(pending)["total_interest"]


def test_rebuild_pending_differentiated_recalculates_interest():
    rows = credit.build_schedule("100000", "12", 4, FIRST, credit.DIFFERENTIATED)
    pending = rows[2:]  # остаток 50 000 на 2 даты
    rebuilt = credit.rebuild_pending(pending, "20000", "12", credit.DIFFERENTIATED)
    assert len(rebuilt) == 2
    # Остаток 30 000 / 2 = 15 000 основного долга в каждой строке
    assert [row["principal"] for row in rebuilt] == [Decimal("15000.00"), Decimal("15000.00")]
    # Проценты на убывающий остаток: 30 000 * 1% = 300, 15 000 * 1% = 150
    assert [row["interest"] for row in rebuilt] == [Decimal("300.00"), Decimal("150.00")]
    assert rebuilt[-1]["balance_after"] == Decimal("0.00")


def test_rebuild_pending_full_repayment_returns_empty():
    rows = _annuity_rows()
    assert credit.rebuild_pending(rows, "100000", "12", credit.ANNUITY) == []


def test_rebuild_pending_validation():
    rows = _annuity_rows()
    with pytest.raises(ValueError):
        credit.rebuild_pending(rows, "0", "12", credit.ANNUITY)
    with pytest.raises(ValueError):
        credit.rebuild_pending(rows, "100000.01", "12", credit.ANNUITY)
    with pytest.raises(ValueError):
        credit.rebuild_pending(rows, "1000", "12", credit.ANNUITY, credit.STRATEGY_TERM)
    with pytest.raises(ValueError):
        credit.rebuild_pending(rows, "1000", "12", credit.ANNUITY, "bullet")


# ============================================================
# СТАТУСЫ, ПРОГРЕСС, СВОДКА
# ============================================================


def test_effective_status():
    today = date(2026, 3, 1)
    assert credit.effective_status(True, date(2026, 2, 1), today) == credit.PAID
    assert credit.effective_status(False, date(2026, 2, 1), today) == credit.OVERDUE
    assert credit.effective_status(False, date(2026, 3, 1), today) == credit.PENDING
    assert credit.effective_status(False, date(2026, 4, 1), today) == credit.PENDING


def test_paid_kind():
    due = date(2026, 3, 1)
    assert credit.paid_kind(True, date(2026, 2, 20), due) == credit.PAID_EARLY
    assert credit.paid_kind(True, due, due) == credit.PAID_SCHEDULED
    assert credit.paid_kind(True, date(2026, 3, 5), due) == credit.PAID_SCHEDULED
    assert credit.paid_kind(False, None, due) is None
    assert credit.paid_kind(True, None, due) is None


def test_progress():
    assert credit.progress("0", "100000") == 0.0
    assert credit.progress("25000", "100000") == 25.0
    assert credit.progress("100000", "100000") == 100.0
    assert credit.progress("1", "3") == 33.33
    # Деление на ноль не ломает расчёт
    assert credit.progress("10", "0") == 0.0


def test_summarize_whole_schedule():
    rows = [dict(row, paid=False, paid_date=None) for row in _annuity_rows()]
    summary = credit.summarize(rows, date(2026, 1, 1))
    assert summary["monthly_payment"] == Decimal("8884.88")
    assert summary["total_interest"] == Decimal("6618.53")
    assert summary["total_payment"] == Decimal("106618.53")
    assert summary["paid_amount"] == Decimal("0.00")
    assert summary["paid_principal"] == Decimal("0.00")
    assert summary["paid_interest"] == Decimal("0.00")
    assert summary["payments_paid"] == 0
    assert summary["payments_total"] == 12
    assert summary["progress"] == 0.0
    assert summary["debt"] == Decimal("100000.00")
    assert summary["nearest_date"] == date(2026, 2, 1)
    assert summary["nearest_amount"] == Decimal("8884.88")


def test_summarize_with_paid_rows():
    rows = [dict(row, paid=False, paid_date=None) for row in _annuity_rows()]
    for index in range(3):
        rows[index]["paid"] = True
        rows[index]["paid_date"] = rows[index]["due_date"]
    summary = credit.summarize(rows, date(2026, 5, 1))
    assert summary["payments_paid"] == 3
    assert summary["payments_total"] == 12
    # 7884.88 + 7963.73 + 8043.37 = 23891.98 (проценты 1000.00 + 921.15 + 841.51)
    assert summary["paid_principal"] == Decimal("23891.98")
    assert summary["paid_interest"] == Decimal("2762.66")
    assert summary["progress"] == 23.89
    assert summary["debt"] == Decimal("76108.02")
    # Ближайший неоплаченный — 4-й платёж (1 мая 2026)
    assert summary["nearest_date"] == date(2026, 5, 1)
    assert summary["nearest_amount"] == Decimal("8884.88")


def test_summarize_fully_paid():
    rows = [dict(row, paid=True, paid_date=row["due_date"]) for row in _annuity_rows()]
    summary = credit.summarize(rows, date(2027, 2, 1))
    assert summary["payments_paid"] == 12
    assert summary["progress"] == 100.0
    assert summary["debt"] == Decimal("0.00")
    assert summary["paid_interest"] == Decimal("6618.53")
    assert summary["nearest_date"] is None
    assert summary["nearest_amount"] is None


def test_summarize_empty_schedule():
    summary = credit.summarize([], date(2026, 1, 1))
    assert summary["payments_total"] == 0
    assert summary["monthly_payment"] == Decimal("0.00")
    assert summary["progress"] == 0.0
    assert summary["debt"] == Decimal("0.00")
    assert summary["nearest_date"] is None


# ============================================================
# ФАКТИЧЕСКАЯ СУММА ПЛАТЕЖА (ОТКЛОНЕНИЕ ОТ ГРАФИКА)
# ============================================================


def _zero_rate_rows():
    return credit.build_schedule("120000", "0", 12, FIRST, credit.ANNUITY)


def test_split_by_amount_plan_matches_schedule_row():
    row = _diff_rows()[0]
    assert credit.split_by_amount(row, "26000.00") == (
        Decimal("1000.00"),
        Decimal("25000.00"),
    )


def test_split_by_amount_overpayment_goes_to_principal():
    row = _diff_rows()[0]
    assert credit.split_by_amount(row, "26004.17") == (
        Decimal("1000.00"),
        Decimal("25004.17"),
    )


def test_split_by_amount_underpayment_reduces_principal():
    row = _diff_rows()[0]
    assert credit.split_by_amount(row, "25000.00") == (
        Decimal("1000.00"),
        Decimal("24000.00"),
    )


def test_split_by_amount_interest_only_has_zero_principal():
    row = _diff_rows()[0]
    assert credit.split_by_amount(row, "1000.00") == (
        Decimal("1000.00"),
        Decimal("0.00"),
    )


def test_split_by_amount_rejects_below_interest():
    row = _diff_rows()[0]
    with pytest.raises(ValueError):
        credit.split_by_amount(row, "999.99")


def test_split_by_amount_rejects_non_positive_amount():
    row = _diff_rows()[0]
    with pytest.raises(ValueError):
        credit.split_by_amount(row, "0")
    with pytest.raises(ValueError):
        credit.split_by_amount(row, "-10")


def test_apply_principal_delta_zero_returns_copy():
    rows = _diff_rows()
    result = credit.apply_principal_delta(rows, "0")
    assert result == rows
    assert result is not rows
    assert result[0] is not rows[0]


def test_apply_principal_delta_overpayment_reduces_tail():
    rows = _diff_rows()
    result = credit.apply_principal_delta(rows, "4.17")
    # Даты, проценты, количество строк и начало графика не меняются
    assert len(result) == len(rows) == 4
    assert [row["due_date"] for row in result] == [row["due_date"] for row in rows]
    assert [row["interest"] for row in result] == [row["interest"] for row in rows]
    assert result[:-1] == rows[:-1]
    # Хвост графика: 25 000.00 − 4,17 = 24 995,83
    assert result[-1]["principal"] == Decimal("24995.83")
    assert result[-1]["amount"] == Decimal("25245.83")
    assert sum(row["principal"] for row in result) == Decimal("99995.83")
    # Исходные строки не мутированы
    assert rows[-1]["principal"] == Decimal("25000.00")


def test_apply_principal_delta_overpayment_cascades_over_tail():
    rows = _diff_rows()
    result = credit.apply_principal_delta(rows, "25000.01")
    # Последняя строка: основной долг обнулён, остались только проценты
    assert result[-1]["principal"] == Decimal("0.00")
    assert result[-1]["amount"] == Decimal("250.00")
    # Остаток переплаты уменьшает предыдущую строку
    assert result[-2]["principal"] == Decimal("24999.99")
    assert result[-2]["amount"] == Decimal("25499.99")
    assert result[0] == rows[0]
    assert sum(row["principal"] for row in result) == Decimal("74999.99")


def test_apply_principal_delta_drops_empty_rows_at_zero_rate():
    rows = _zero_rate_rows()
    result = credit.apply_principal_delta(rows, "10000.00")
    # Проценты нулевые — последняя строка обнулилась и исчезла из графика
    assert len(result) == 11
    assert sum(row["principal"] for row in result) == Decimal("110000.00")
    assert all(row["amount"] > 0 for row in result)


def test_apply_principal_delta_underpayment_increases_last_row():
    rows = _diff_rows()
    result = credit.apply_principal_delta(rows, "-4.17")
    assert len(result) == 4
    assert result[-1]["principal"] == Decimal("25004.17")
    assert result[-1]["amount"] == Decimal("25254.17")
    assert result[1] == rows[1]
    assert sum(row["principal"] for row in result) == Decimal("100004.17")


def test_apply_principal_delta_keeps_amount_equal_principal_plus_interest():
    result = credit.apply_principal_delta(_annuity_rows(), "12.34")
    for row in result:
        assert row["amount"] == row["principal"] + row["interest"]


def test_apply_principal_delta_overpayment_of_whole_principal():
    result = credit.apply_principal_delta(_diff_rows(), "100000.00")
    # Основной долг закрыт, в строках остаются только проценты
    assert [row["principal"] for row in result] == [Decimal("0.00")] * 4
    assert [row["amount"] for row in result] == [
        Decimal("1000.00"),
        Decimal("750.00"),
        Decimal("500.00"),
        Decimal("250.00"),
    ]


def test_apply_principal_delta_overpayment_above_debt_raises():
    with pytest.raises(ValueError):
        credit.apply_principal_delta(_diff_rows(), "100000.01")


def test_apply_principal_delta_empty_schedule():
    assert credit.apply_principal_delta([], "0") == []
    with pytest.raises(ValueError):
        credit.apply_principal_delta([], "-1")
    with pytest.raises(ValueError):
        credit.apply_principal_delta([], "1")


# ============================================================
# СЛОЙ БД: КАТЕГОРИИ КРЕДИТА, СТРОКИ ГРАФИКА ДЛЯ API
# ============================================================


def test_ensure_credit_categories_are_system_and_reused(db_session, auth_user):
    income = credit.ensure_credit_income_category(db_session, auth_user.id)
    db_session.commit()
    assert income.kind == "income"
    assert income.name == credit.CREDIT_INCOME_CATEGORY_NAME
    assert income.is_system is True

    expense = credit.ensure_credit_interest_category(db_session, auth_user.id)
    db_session.commit()
    assert expense.kind == "expense"
    assert expense.name == credit.CREDIT_INTEREST_CATEGORY_NAME
    assert expense.is_system is True

    # Повторный вызов возвращает ту же категорию (поиск по имени + виду)
    assert credit.ensure_credit_income_category(db_session, auth_user.id).id == income.id
    assert credit.ensure_credit_interest_category(db_session, auth_user.id).id == expense.id
    # Категории разных видов — разные записи
    assert income.id != expense.id


def _orm_payments(rows, paid_indexes=()):
    from app.modules.accounting.models import CreditPayment

    return [
        CreditPayment(
            id=index + 1,
            user_id=1,
            account_id=1,
            due_date=row["due_date"],
            amount=row["amount"],
            principal=row["principal"],
            interest=row["interest"],
            paid=index in paid_indexes,
            paid_date=row["due_date"] if index in paid_indexes else None,
            status=credit.PAID if index in paid_indexes else credit.PENDING,
        )
        for index, row in enumerate(rows)
    ]


def test_schedule_out_computes_balance_after_and_statuses():
    rows = credit.build_schedule("100000", "12", 4, FIRST, credit.ANNUITY)
    payments = _orm_payments(rows)
    schedule = credit._schedule_out(payments, date(2026, 1, 1))
    assert len(schedule) == 4
    # Остаток после платежа совпадает с чистым расчётом графика
    assert [item.balance_after for item in schedule] == [row["balance_after"] for row in rows]
    assert schedule[-1].balance_after == Decimal("0.00")
    # На 1 января 2026 все платежи ещё впереди
    assert [item.status for item in schedule] == [credit.PENDING] * 4
    assert [item.paid_kind for item in schedule] == [None] * 4
    assert [item.id for item in schedule] == [1, 2, 3, 4]
    assert schedule[0].amount == schedule[0].principal + schedule[0].interest


def test_schedule_out_marks_overdue_and_paid_kind():
    rows = credit.build_schedule("100000", "12", 4, FIRST, credit.ANNUITY)
    schedule = credit._schedule_out(_orm_payments(rows, paid_indexes=(0,)), date(2026, 3, 15))
    # Первый платёж оплачен в срок, второй (1 марта) — просрочен, третий (1 апреля) — впереди
    assert schedule[0].paid is True
    assert schedule[0].status == credit.PAID
    assert schedule[0].paid_kind == credit.PAID_SCHEDULED
    assert schedule[1].status == credit.OVERDUE
    assert schedule[2].status == credit.PENDING
    assert schedule[3].status == credit.PENDING


# ============================================================
# API: СЧЁТ «КРЕДИТ» — СОЗДАНИЕ, ВЫДАЧА, ВАЛИДАЦИЯ, ОТЧЁТЫ
# ============================================================

BASE = "/api/v1/accounting"
FIRST_PAYMENT = "2027-02-01"
LOAN_AMOUNT = "100000.00"


def _create_account(client, headers, name="Карта", type_="card", **fields):
    payload = {"name": name, "type": type_}
    payload.update(fields)
    response = client.post(f"{BASE}/accounts", json=payload, headers=headers)
    assert response.status_code == 201, response.text
    return response.json()


def _loan_payload(payment_account_id, **overrides):
    payload = {
        "name": "Кредит",
        "type": "credit",
        "creditLimit": LOAN_AMOUNT,
        "interestRate": "12",
        "termMonths": 4,
        "paymentType": credit.ANNUITY,
        "firstPaymentDate": FIRST_PAYMENT,
        "paymentAccountId": payment_account_id,
    }
    payload.update(overrides)
    return payload


def _create_credit(client, headers, payment_account_id, **overrides):
    response = client.post(
        f"{BASE}/accounts", json=_loan_payload(payment_account_id, **overrides), headers=headers
    )
    assert response.status_code == 201, response.text
    return response.json()


def _accounts_by_id(client, headers):
    response = client.get(f"{BASE}/accounts", headers=headers)
    assert response.status_code == 200, response.text
    return {item["id"]: item for item in response.json()}


def _transactions(client, headers, **params):
    response = client.get(f"{BASE}/transactions", params=params, headers=headers)
    assert response.status_code == 200, response.text
    return response.json()["items"]


def test_credit_account_creates_schedule_and_disbursement(client, auth_headers):
    card = _create_account(client, auth_headers, initialBalance="200000.00")
    loan = _create_credit(client, auth_headers, card["id"])

    expected = credit.build_schedule(LOAN_AMOUNT, "12", 4, date(2027, 2, 1), credit.ANNUITY)
    total_interest = sum((row["interest"] for row in expected), credit.ZERO)

    assert loan["type"] == "credit"
    assert _d(loan["creditLimit"]) == Decimal(LOAN_AMOUNT)
    assert loan["paymentAccountId"] == card["id"]
    assert loan["termMonths"] == 4
    assert loan["paymentType"] == credit.ANNUITY
    assert loan["firstPaymentDate"] == FIRST_PAYMENT
    # Долг — сумма кредита, баланс счёта показывается минус долг
    assert _d(loan["debt"]) == Decimal(LOAN_AMOUNT)
    assert _d(loan["balance"]) == Decimal("-100000.00")
    assert _d(loan["monthlyPayment"]) == expected[0]["amount"]
    assert _d(loan["totalInterest"]) == total_interest
    assert _d(loan["totalPayment"]) == total_interest + Decimal(LOAN_AMOUNT)
    assert loan["paymentsPaid"] == 0
    assert loan["paymentsTotal"] == 4
    assert loan["progress"] == 0.0
    assert loan["nearestPaymentDate"] == FIRST_PAYMENT
    assert _d(loan["nearestPaymentAmount"]) == expected[0]["amount"]

    # Выдача — income на счёт-источник (source='credit_disbursement')
    disbursements = [
        tx
        for tx in _transactions(client, auth_headers, accountId=card["id"])
        if tx["source"] == "credit_disbursement"
    ]
    assert len(disbursements) == 1
    assert disbursements[0]["kind"] == "income"
    assert _d(disbursements[0]["amount"]) == Decimal(LOAN_AMOUNT)
    assert disbursements[0]["categoryId"] is not None
    assert disbursements[0]["isSystem"] is True

    # Выдача не увеличивает баланс карты: деньги ушли в банк как первый взнос
    accounts = _accounts_by_id(client, auth_headers)
    assert _d(accounts[card["id"]]["balance"]) == Decimal("200000.00")

    # Выдача кредита — не доход: в отчёты не попадает
    summary = client.get(f"{BASE}/reports/summary", headers=auth_headers)
    assert summary.status_code == 200, summary.text
    assert _d(summary.json()["income"]) == Decimal("0.00")
    income_report = client.get(
        f"{BASE}/reports/by-category", params={"kind": "income"}, headers=auth_headers
    )
    assert income_report.status_code == 200, income_report.text
    assert income_report.json()["items"] == []
    monthly = client.get(f"{BASE}/reports/monthly", params={"year": 2026}, headers=auth_headers)
    assert monthly.status_code == 200, monthly.text
    assert all(_d(point["income"]) == Decimal("0.00") for point in monthly.json()["months"])


def test_credit_account_ignores_initial_balance(client, auth_headers):
    """У счёта «Кредит» нет начального остатка: баланс — только минус долг по графику."""
    card = _create_account(client, auth_headers, initialBalance="200000.00")
    loan = _create_credit(client, auth_headers, card["id"], initialBalance="555000.00")

    # Присланный initialBalance игнорируется — счёт открывается без денег
    assert _d(loan["initialBalance"]) == Decimal("0.00")
    assert _d(loan["balance"]) == Decimal("-100000.00")
    assert _d(loan["debt"]) == Decimal(LOAN_AMOUNT)

    listed = _accounts_by_id(client, auth_headers)[loan["id"]]
    assert _d(listed["initialBalance"]) == Decimal("0.00")
    assert _d(listed["balance"]) == Decimal("-100000.00")

    # PATCH не возвращает начальный остаток
    patched = client.patch(
        f"{BASE}/accounts/{loan['id']}",
        json={"initialBalance": "777.00"},
        headers=auth_headers,
    )
    assert patched.status_code == 200, patched.text
    assert _d(patched.json()["initialBalance"]) == Decimal("0.00")
    assert _d(patched.json()["balance"]) == Decimal("-100000.00")


def test_credit_account_requires_all_terms(client, auth_headers):
    card = _create_account(client, auth_headers)
    base = _loan_payload(card["id"])
    for field in (
        "creditLimit",
        "interestRate",
        "termMonths",
        "paymentType",
        "firstPaymentDate",
        "paymentAccountId",
    ):
        payload = dict(base)
        payload.pop(field)
        response = client.post(f"{BASE}/accounts", json=payload, headers=auth_headers)
        assert response.status_code == 400, f"{field}: {response.text}"

    # Срок/тип платежей у обычного счёта — 400
    response = client.post(
        f"{BASE}/accounts",
        json={"name": "Карта", "type": "card", "termMonths": 4, "paymentType": "annuity"},
        headers=auth_headers,
    )
    assert response.status_code == 400

    # Условия кредитной карты у кредита — 400
    response = client.post(
        f"{BASE}/accounts", json=_loan_payload(card["id"], statementDay=8), headers=auth_headers
    )
    assert response.status_code == 400

    # Счёт для платежей не существует — 404
    response = client.post(f"{BASE}/accounts", json=_loan_payload(999999), headers=auth_headers)
    assert response.status_code == 404

    # Счёт для платежей не может быть другим кредитом
    loan = _create_credit(client, auth_headers, card["id"])
    response = client.post(
        f"{BASE}/accounts",
        json=_loan_payload(loan["id"], name="Кредит 2"),
        headers=auth_headers,
    )
    assert response.status_code == 400


def test_credit_manual_operations_and_transfers_are_blocked(client, auth_headers):
    card = _create_account(client, auth_headers, initialBalance="200000.00")
    loan = _create_credit(client, auth_headers, card["id"])
    categories = client.get(f"{BASE}/categories", params={"kind": "expense"}, headers=auth_headers)
    assert categories.status_code == 200, categories.text
    category_id = categories.json()[0]["id"]

    # Ручная операция по кредитному счёту — 400
    response = client.post(
        f"{BASE}/transactions",
        json={
            "accountId": loan["id"],
            "categoryId": category_id,
            "amount": "1000.00",
            "occurredAt": "2027-01-10T00:00:00",
        },
        headers=auth_headers,
    )
    assert response.status_code == 400

    # Перевод на кредитный счёт — 400
    response = client.post(
        f"{BASE}/transfers",
        json={
            "fromAccountId": card["id"],
            "toAccountId": loan["id"],
            "amount": "1000.00",
            "occurredAt": "2027-01-10T00:00:00",
        },
        headers=auth_headers,
    )
    assert response.status_code == 400

    # Удалить счёт с графиком платежей нельзя
    response = client.delete(f"{BASE}/accounts/{loan['id']}", headers=auth_headers)
    assert response.status_code == 400

    # Выдачу кредита нельзя удалить руками (операция system/credit)
    disbursement = [
        tx
        for tx in _transactions(client, auth_headers, accountId=card["id"])
        if tx["source"] == "credit_disbursement"
    ][0]
    assert (
        client.delete(f"{BASE}/transactions/{disbursement['id']}", headers=auth_headers).status_code
        == 400
    )


def test_credit_update_terms_rebuilds_schedule_before_first_payment(client, auth_headers):
    card = _create_account(client, auth_headers, initialBalance="300000.00")
    loan = _create_credit(client, auth_headers, card["id"])

    # До первой оплаты условия меняются, график пересобирается
    response = client.patch(
        f"{BASE}/accounts/{loan['id']}", json={"termMonths": 6}, headers=auth_headers
    )
    assert response.status_code == 200, response.text
    updated = response.json()
    assert updated["termMonths"] == 6
    assert updated["paymentsTotal"] == 6
    assert updated["paymentsPaid"] == 0
    assert _d(updated["debt"]) == Decimal(LOAN_AMOUNT)
    # Платёж по графику на 6 месяцев меньше, чем на 4
    assert _d(updated["monthlyPayment"]) < _d(loan["monthlyPayment"])

    # Новый лимит меняет и сумму выдачи на счёте-источнике
    response = client.patch(
        f"{BASE}/accounts/{loan['id']}",
        json={"creditLimit": "120000.00"},
        headers=auth_headers,
    )
    assert response.status_code == 200, response.text
    assert _d(response.json()["debt"]) == Decimal("120000.00")
    disbursement = [
        tx
        for tx in _transactions(client, auth_headers, accountId=card["id"])
        if tx["source"] == "credit_disbursement"
    ][0]
    assert _d(disbursement["amount"]) == Decimal("120000.00")

    # Имя меняется свободно, тип счёта с графиком — нельзя
    response = client.patch(
        f"{BASE}/accounts/{loan['id']}", json={"name": "Ипотека"}, headers=auth_headers
    )
    assert response.status_code == 200, response.text
    assert response.json()["name"] == "Ипотека"

    response = client.patch(
        f"{BASE}/accounts/{loan['id']}", json={"type": "cash"}, headers=auth_headers
    )
    assert response.status_code == 400


# ============================================================
# API: ПЛАТЕЖИ, ДОСРОЧКА, ДЕТАЛИ, БЛИЖАЙШИЕ ПЛАТЕЖИ, ПРЕДПРОСМОТР
# ============================================================


def _detail(client, headers, account_id):
    response = client.get(f"{BASE}/credit/{account_id}", headers=headers)
    assert response.status_code == 200, response.text
    return response.json()


def test_credit_pay_creates_transfer_and_interest_expense(client, auth_headers):
    card = _create_account(client, auth_headers, initialBalance="200000.00")
    loan = _create_credit(client, auth_headers, card["id"])
    schedule = _detail(client, auth_headers, loan["id"])["schedule"]
    assert len(schedule) == 4
    first, second = schedule[0], schedule[1]

    response = client.post(
        f"{BASE}/credit/{loan['id']}/pay",
        json={"paymentIds": [first["id"], second["id"]], "paidDate": "2027-02-01"},
        headers=auth_headers,
    )
    assert response.status_code == 200, response.text
    result = response.json()
    assert _d(result["principal"]) == _d(first["principal"]) + _d(second["principal"])
    assert _d(result["interest"]) == _d(first["interest"]) + _d(second["interest"])
    assert _d(result["amount"]) == _d(result["principal"])
    assert result["transactionId"] > 0
    assert result["interestTransactionId"] > 0

    # Строки графика оплачены
    assert result["schedule"][0]["paid"] is True
    assert result["schedule"][0]["status"] == credit.PAID
    assert result["schedule"][0]["paidKind"] == credit.PAID_SCHEDULED
    assert result["schedule"][1]["paid"] is True
    assert result["schedule"][2]["paid"] is False

    # Операции: перевод основного долга + расход процентов по счёту-источнику
    tx_by_id = {tx["id"]: tx for tx in _transactions(client, auth_headers, limit=100)}
    transfer = tx_by_id[result["transactionId"]]
    assert transfer["kind"] == "transfer"
    assert transfer["source"] == credit.PAYMENT_SOURCE
    assert transfer["accountId"] == card["id"]
    assert transfer["toAccountId"] == loan["id"]
    interest_tx = tx_by_id[result["interestTransactionId"]]
    assert interest_tx["kind"] == "expense"
    assert interest_tx["source"] == credit.INTEREST_SOURCE
    assert interest_tx["accountId"] == card["id"]

    # Долг уменьшился, прогресс вырос, баланс — минус долг
    loan_after = _accounts_by_id(client, auth_headers)[loan["id"]]
    assert _d(loan_after["debt"]) == Decimal(LOAN_AMOUNT) - _d(result["principal"])
    assert loan_after["progress"] > 0
    assert loan_after["paymentsPaid"] == 2
    assert _d(loan_after["balance"]) == -_d(loan_after["debt"])

    # Повторная оплата той же строки — 400
    response = client.post(
        f"{BASE}/credit/{loan['id']}/pay",
        json={"paymentIds": [first["id"]]},
        headers=auth_headers,
    )
    assert response.status_code == 400

    # Операции кредита защищены от ручной правки и удаления
    for tx in (transfer, interest_tx):
        patched = client.patch(
            f"{BASE}/transactions/{tx['id']}", json={"comment": "правка"}, headers=auth_headers
        )
        assert patched.status_code == 400
        deleted = client.delete(f"{BASE}/transactions/{tx['id']}", headers=auth_headers)
        assert deleted.status_code == 400

    # После первой оплаты условия кредита менять нельзя, а имя — можно
    response = client.patch(
        f"{BASE}/accounts/{loan['id']}", json={"interestRate": "15"}, headers=auth_headers
    )
    assert response.status_code == 400
    response = client.patch(
        f"{BASE}/accounts/{loan['id']}", json={"name": "Автокредит"}, headers=auth_headers
    )
    assert response.status_code == 200, response.text
    assert response.json()["name"] == "Автокредит"


def test_credit_prepay_reduces_debt_and_closes_loan(client, auth_headers):
    card = _create_account(client, auth_headers, initialBalance="200000.00")
    loan = _create_credit(client, auth_headers, card["id"])
    before = _detail(client, auth_headers, loan["id"])["schedule"]

    response = client.post(
        f"{BASE}/credit/{loan['id']}/prepay",
        json={"amount": "10000.00", "paidDate": "2027-02-01"},
        headers=auth_headers,
    )
    assert response.status_code == 200, response.text
    result = response.json()
    assert _d(result["amount"]) == Decimal("10000.00")
    assert _d(result["principal"]) == Decimal("10000.00")
    # Даты и число платежей те же, платёж стал меньше
    assert [item["dueDate"] for item in result["schedule"]] == [item["dueDate"] for item in before]
    assert _d(result["schedule"][0]["amount"]) < _d(before[0]["amount"])
    loan_after = _accounts_by_id(client, auth_headers)[loan["id"]]
    assert _d(loan_after["debt"]) == Decimal("90000.00")
    assert _d(loan_after["totalInterest"]) < _d(loan["totalInterest"])

    # Сумма больше остатка основного долга — 400
    response = client.post(
        f"{BASE}/credit/{loan['id']}/prepay", json={"amount": "90000.01"}, headers=auth_headers
    )
    assert response.status_code == 400

    # Стратегия сокращения срока пока не поддерживается — 400
    response = client.post(
        f"{BASE}/credit/{loan['id']}/prepay",
        json={"amount": "1000.00", "strategy": "term"},
        headers=auth_headers,
    )
    assert response.status_code == 400

    # Полное досрочное погашение закрывает график
    response = client.post(
        f"{BASE}/credit/{loan['id']}/prepay",
        json={"amount": "90000.00", "paidDate": "2027-02-01"},
        headers=auth_headers,
    )
    assert response.status_code == 200, response.text
    result = response.json()
    assert all(item["paid"] for item in result["schedule"])
    closed = _accounts_by_id(client, auth_headers)[loan["id"]]
    assert _d(closed["debt"]) == Decimal("0.00")
    assert closed["progress"] == 100.0
    assert closed["paymentsPaid"] == closed["paymentsTotal"]
    assert _d(closed["balance"]) == Decimal("0.00")

    # По закрытому кредиту досрочка невозможна
    response = client.post(
        f"{BASE}/credit/{loan['id']}/prepay", json={"amount": "100.00"}, headers=auth_headers
    )
    assert response.status_code == 400


def test_credit_preview_upcoming_and_detail_endpoints(client, auth_headers):
    card = _create_account(client, auth_headers, initialBalance="100000.00")

    response = client.post(
        f"{BASE}/credit/preview",
        json={
            "amount": "50000.00",
            "interestRate": "15",
            "termMonths": 2,
            "paymentType": credit.ANNUITY,
            "firstPaymentDate": FIRST_PAYMENT,
        },
        headers=auth_headers,
    )
    assert response.status_code == 200, response.text
    preview = response.json()
    assert preview["firstPaymentDate"] == FIRST_PAYMENT
    assert _d(preview["monthlyPayment"]) == Decimal("25469.72")
    assert _d(preview["totalInterest"]) == Decimal("939.44")
    assert len(preview["schedule"]) == 2
    assert preview["schedule"][0]["index"] == 1
    assert _d(preview["schedule"][0]["interest"]) == Decimal("625.00")
    assert _d(preview["schedule"][-1]["balanceAfter"]) == Decimal("0.00")

    # Без даты первого платежа — берётся следующий месяц, график строится
    response = client.post(
        f"{BASE}/credit/preview",
        json={"amount": "10000.00", "interestRate": "0", "termMonths": 2},
        headers=auth_headers,
    )
    assert response.status_code == 200, response.text
    assert len(response.json()["schedule"]) == 2

    # Неверный тип платежей — 400
    response = client.post(
        f"{BASE}/credit/preview",
        json={"amount": "10000.00", "interestRate": "12", "termMonths": 2, "paymentType": "bullet"},
        headers=auth_headers,
    )
    assert response.status_code == 400

    # Кредитов ещё нет — ближайших платежей нет
    empty = client.get(f"{BASE}/credit/upcoming", headers=auth_headers)
    assert empty.status_code == 200, empty.text
    assert empty.json()["items"] == []

    loan = _create_credit(client, auth_headers, card["id"])
    expected = credit.build_schedule(LOAN_AMOUNT, "12", 4, date(2027, 2, 1), credit.ANNUITY)

    upcoming = client.get(f"{BASE}/credit/upcoming", headers=auth_headers)
    assert upcoming.status_code == 200, upcoming.text
    data = upcoming.json()
    assert len(data["items"]) == 4
    assert data["items"][0]["date"] == FIRST_PAYMENT
    assert _d(data["items"][0]["amount"]) == expected[0]["amount"]
    assert data["items"][0]["count"] == 1
    assert data["items"][0]["isOverdue"] is False
    assert _d(data["total"]) == sum((row["amount"] for row in expected), credit.ZERO)
    assert _d(data["totalInterest"]) == sum((row["interest"] for row in expected), credit.ZERO)

    # Детали: график, ближайшие платежи, операции (включая выдачу кредита)
    detail = _detail(client, auth_headers, loan["id"])
    assert len(detail["schedule"]) == 4
    assert [item["status"] for item in detail["schedule"]] == [credit.PENDING] * 4
    assert _d(detail["schedule"][-1]["balanceAfter"]) == Decimal("0.00")
    assert _d(detail["account"]["debt"]) == Decimal(LOAN_AMOUNT)
    assert len(detail["upcomingPayments"]) == 4
    assert [tx["source"] for tx in detail["operations"]] == ["credit_disbursement"]

    # Детали: не кредит — 400, несуществующий — 404
    assert client.get(f"{BASE}/credit/{card['id']}", headers=auth_headers).status_code == 400
    assert client.get(f"{BASE}/credit/999999", headers=auth_headers).status_code == 404
    assert (
        client.post(
            f"{BASE}/credit/{card['id']}/pay", json={"paymentIds": [1]}, headers=auth_headers
        ).status_code
        == 400
    )


def test_credit_pay_actual_amount_overpayment_reduces_tail(client, auth_headers):
    card = _create_account(client, auth_headers, initialBalance="200000.00")
    loan = _create_credit(client, auth_headers, card["id"])
    before = _detail(client, auth_headers, loan["id"])["schedule"]
    first = before[0]
    overpay = Decimal("4.17")
    actual = _d(first["amount"]) + overpay

    response = client.post(
        f"{BASE}/credit/{loan['id']}/pay",
        json={"paymentIds": [first["id"]], "amount": str(actual), "paidDate": FIRST_PAYMENT},
        headers=auth_headers,
    )
    assert response.status_code == 200, response.text
    result = response.json()

    # Проценты плановые, переплата ушла в основной долг, отклонение — в ответе
    assert _d(result["interest"]) == _d(first["interest"])
    assert _d(result["principal"]) == _d(first["principal"]) + overpay
    assert _d(result["deviation"]) == overpay

    # Даты, число строк и проценты не изменились
    after = result["schedule"]
    assert len(after) == len(before)
    assert [row["dueDate"] for row in after] == [row["dueDate"] for row in before]
    assert [_d(row["interest"]) for row in after] == [_d(row["interest"]) for row in before]
    # Хвост графика уменьшился на переплату
    assert _d(after[-1]["principal"]) == _d(before[-1]["principal"]) - overpay
    assert _d(after[-1]["amount"]) == _d(before[-1]["amount"]) - overpay
    # Оплаченная строка хранит факт, неоплаченные — без paidAmount
    assert _d(after[0]["paidAmount"]) == actual
    assert _d(after[0]["amount"]) == actual
    assert all(row["paidAmount"] is None for row in after[1:])

    # Долг уменьшился на фактический основной долг, итог графика не изменился
    loan_after = _accounts_by_id(client, auth_headers)[loan["id"]]
    assert _d(loan_after["debt"]) == Decimal(LOAN_AMOUNT) - (_d(first["principal"]) + overpay)
    assert _d(loan_after["paidAmount"]) == actual
    assert _d(loan_after["totalPayment"]) == _d(loan["totalPayment"])


def test_credit_pay_actual_amount_underpayment_increases_tail(client, auth_headers):
    card = _create_account(client, auth_headers, initialBalance="200000.00")
    loan = _create_credit(client, auth_headers, card["id"])
    before = _detail(client, auth_headers, loan["id"])["schedule"]
    first = before[0]
    underpay = Decimal("10.00")
    actual = _d(first["amount"]) - underpay

    response = client.post(
        f"{BASE}/credit/{loan['id']}/pay",
        json={"paymentIds": [first["id"]], "amount": str(actual), "paidDate": FIRST_PAYMENT},
        headers=auth_headers,
    )
    assert response.status_code == 200, response.text
    result = response.json()

    # Недоплата уменьшила основной долг строки, остаток ушёл в хвост графика
    assert _d(result["interest"]) == _d(first["interest"])
    assert _d(result["principal"]) == _d(first["principal"]) - underpay
    assert _d(result["deviation"]) == -underpay

    after = result["schedule"]
    assert len(after) == len(before)
    assert [row["dueDate"] for row in after] == [row["dueDate"] for row in before]
    assert _d(after[-1]["principal"]) == _d(before[-1]["principal"]) + underpay
    assert _d(after[-1]["amount"]) == _d(before[-1]["amount"]) + underpay
    assert _d(after[0]["paidAmount"]) == actual

    loan_after = _accounts_by_id(client, auth_headers)[loan["id"]]
    assert _d(loan_after["debt"]) == Decimal(LOAN_AMOUNT) - (_d(first["principal"]) - underpay)
    assert _d(loan_after["paidAmount"]) == actual
    assert _d(loan_after["totalPayment"]) == _d(loan["totalPayment"])


def test_credit_pay_without_amount_keeps_plan(client, auth_headers):
    card = _create_account(client, auth_headers, initialBalance="200000.00")
    loan = _create_credit(client, auth_headers, card["id"])
    before = _detail(client, auth_headers, loan["id"])["schedule"]

    # Без amount — плановая сумма, отклонение 0
    response = client.post(
        f"{BASE}/credit/{loan['id']}/pay",
        json={"paymentIds": [before[0]["id"]], "paidDate": FIRST_PAYMENT},
        headers=auth_headers,
    )
    assert response.status_code == 200, response.text
    result = response.json()
    assert _d(result["deviation"]) == Decimal("0.00")
    assert _d(result["principal"]) == _d(before[0]["principal"])
    assert _d(result["interest"]) == _d(before[0]["interest"])
    assert [_d(row["amount"]) for row in result["schedule"]] == [
        _d(row["amount"]) for row in before
    ]
    assert _d(result["schedule"][0]["paidAmount"]) == _d(before[0]["amount"])
    assert result["schedule"][1]["paidAmount"] is None

    # amount равен плану — график не меняется, отклонение 0
    response = client.post(
        f"{BASE}/credit/{loan['id']}/pay",
        json={
            "paymentIds": [before[1]["id"]],
            "amount": before[1]["amount"],
            "paidDate": FIRST_PAYMENT,
        },
        headers=auth_headers,
    )
    assert response.status_code == 200, response.text
    result = response.json()
    assert _d(result["deviation"]) == Decimal("0.00")
    assert [_d(row["principal"]) for row in result["schedule"]] == [
        _d(row["principal"]) for row in before
    ]
    loan_after = _accounts_by_id(client, auth_headers)[loan["id"]]
    assert loan_after["paymentsPaid"] == 2


def test_credit_pay_actual_amount_validation(client, auth_headers):
    card = _create_account(client, auth_headers, initialBalance="200000.00")
    loan = _create_credit(client, auth_headers, card["id"])
    schedule = _detail(client, auth_headers, loan["id"])["schedule"]
    first = schedule[0]

    def _pay_with(amount):
        return client.post(
            f"{BASE}/credit/{loan['id']}/pay",
            json={
                "paymentIds": [first["id"]],
                "amount": amount,
                "paidDate": FIRST_PAYMENT,
            },
            headers=auth_headers,
        )

    # Меньше начисленных процентов — 400
    assert _pay_with(str(_d(first["interest"]) - Decimal("0.01"))).status_code == 400
    # Ноль и отрицательная сумма — отсекает схема (422)
    assert _pay_with("0").status_code == 422
    assert _pay_with("-100.00").status_code == 422
    # Переплата больше остатка основного долга — 400
    pending = sum((_d(row["principal"]) for row in schedule[1:]), credit.ZERO)
    overpay_all = _d(first["amount"]) + pending + Decimal("0.01")
    assert _pay_with(str(overpay_all)).status_code == 400

    # После ошибок график не тронут
    after = _detail(client, auth_headers, loan["id"])["schedule"]
    assert [row["paid"] for row in after] == [False] * 4
    assert [_d(row["amount"]) for row in after] == [_d(row["amount"]) for row in schedule]


def test_credit_prepay_returns_zero_deviation(client, auth_headers):
    card = _create_account(client, auth_headers, initialBalance="200000.00")
    loan = _create_credit(client, auth_headers, card["id"])
    response = client.post(
        f"{BASE}/credit/{loan['id']}/prepay",
        json={"amount": "10000.00", "paidDate": FIRST_PAYMENT},
        headers=auth_headers,
    )
    assert response.status_code == 200, response.text
    assert _d(response.json()["deviation"]) == Decimal("0.00")


# ============================================================
# API: ВЫДАЧА КРЕДИТА — НЕ ДОХОД И НЕ ПОСТУПЛЕНИЕ
# ============================================================


def _category(client, headers, kind):
    """Обычная (не системная) категория вида ``kind`` — «Зарплата» / «Продукты»."""
    response = client.get(f"{BASE}/categories", params={"kind": kind}, headers=headers)
    assert response.status_code == 200, response.text
    return next(item for item in response.json() if not item["isSystem"] and not item["isArchived"])


def _income_category(client, headers):
    """Обычная (не системная) категория дохода — например, «Зарплата»."""
    return _category(client, headers, "income")


def test_credit_disbursement_excluded_from_income_sums(client, auth_headers):
    """Выдача кредита не раздувает «Поступления», «Доходы за период» и «Итого»."""
    card = _create_account(client, auth_headers, initialBalance="200000.00")
    loan = _create_credit(client, auth_headers, card["id"])
    salary = _income_category(client, auth_headers)

    created = client.post(
        f"{BASE}/transactions",
        json={
            "accountId": card["id"],
            "categoryId": salary["id"],
            "amount": "30000.00",
            "occurredAt": f"{date.today().isoformat()}T12:00:00",
        },
        headers=auth_headers,
    )
    assert created.status_code == 201, created.text

    # В списке операций выдача есть, но в сумме поступлений её нет
    listed = client.get(
        f"{BASE}/transactions", params={"accountId": card["id"]}, headers=auth_headers
    )
    assert listed.status_code == 200, listed.text
    data = listed.json()
    incomes = [tx for tx in data["items"] if tx["kind"] == "income"]
    assert sorted(_d(tx["amount"]) for tx in incomes) == [
        Decimal("30000.00"),
        Decimal(LOAN_AMOUNT),
    ]
    assert _d(data["sumIncome"]) == Decimal("30000.00")
    assert _d(data["sumExpense"]) == Decimal("0.00")
    assert _d(data["sumTransfer"]) == Decimal("0.00")

    # Отчёты: сводка, категории, дни, месяцы — тоже без выдачи
    summary = client.get(f"{BASE}/reports/summary", headers=auth_headers)
    assert summary.status_code == 200, summary.text
    assert _d(summary.json()["income"]) == Decimal("30000.00")
    assert _d(summary.json()["expense"]) == Decimal("0.00")
    assert _d(summary.json()["balance"]) == Decimal("30000.00")

    by_category = client.get(
        f"{BASE}/reports/by-category", params={"kind": "income"}, headers=auth_headers
    )
    assert by_category.status_code == 200, by_category.text
    assert _d(by_category.json()["total"]) == Decimal("30000.00")
    assert [item["name"] for item in by_category.json()["items"]] == [salary["name"]]

    daily = client.get(f"{BASE}/reports/daily", params={"kind": "income"}, headers=auth_headers)
    assert daily.status_code == 200, daily.text
    assert _d(daily.json()["total"]) == Decimal("30000.00")

    monthly = client.get(
        f"{BASE}/reports/monthly", params={"year": date.today().year}, headers=auth_headers
    )
    assert monthly.status_code == 200, monthly.text
    monthly_income = sum(
        (_d(point["income"]) for point in monthly.json()["months"]), Decimal("0.00")
    )
    assert monthly_income == Decimal("30000.00")

    # Оплата кредита: основной долг — перевод, проценты — расход, но не доход
    schedule = _detail(client, auth_headers, loan["id"])["schedule"]
    paid = client.post(
        f"{BASE}/credit/{loan['id']}/pay",
        json={"paymentIds": [schedule[0]["id"]], "paidDate": "2027-02-01"},
        headers=auth_headers,
    )
    assert paid.status_code == 200, paid.text
    result = paid.json()

    after = client.get(
        f"{BASE}/transactions", params={"accountId": card["id"]}, headers=auth_headers
    )
    assert after.status_code == 200, after.text
    after_data = after.json()
    assert _d(after_data["sumIncome"]) == Decimal("30000.00")
    assert _d(after_data["sumExpense"]) == _d(result["interest"])
    assert _d(after_data["sumTransfer"]) == _d(result["principal"])

    summary_after = client.get(f"{BASE}/reports/summary", headers=auth_headers)
    assert summary_after.status_code == 200, summary_after.text
    assert _d(summary_after.json()["income"]) == Decimal("30000.00")
    assert _d(summary_after.json()["expense"]) == _d(result["interest"])

    expenses = client.get(
        f"{BASE}/reports/by-category", params={"kind": "expense"}, headers=auth_headers
    )
    assert expenses.status_code == 200, expenses.text
    assert _d(expenses.json()["total"]) == _d(result["interest"])


def test_credit_disbursement_excluded_from_balances(client, auth_headers):
    """Выдача кредита не увеличивает баланс счёта-источника и не искажает общий баланс.

    «Наличные» = 30 000 (зарплата) − 4 000 (расход) = 26 000 — без выдачи
    (1 793 940 в примере со стенда). Счёт «Кредит» — минус долг, в списке
    операций выдача остаётся.
    """
    cash = _create_account(client, auth_headers, name="Наличные", initialBalance="0.00")
    loan = _create_credit(client, auth_headers, cash["id"])
    salary = _category(client, auth_headers, "income")
    groceries = _category(client, auth_headers, "expense")
    moment = f"{date.today().isoformat()}T12:00:00"
    for category, amount in ((salary, "30000.00"), (groceries, "4000.00")):
        created = client.post(
            f"{BASE}/transactions",
            json={
                "accountId": cash["id"],
                "categoryId": category["id"],
                "amount": amount,
                "occurredAt": moment,
            },
            headers=auth_headers,
        )
        assert created.status_code == 201, created.text

    accounts = _accounts_by_id(client, auth_headers)
    # Баланс «Наличных» — только реальные движения пользователя
    assert _d(accounts[cash["id"]]["balance"]) == Decimal("26000.00")
    # Кредит — обязательство: баланс равен минус долгу
    assert _d(accounts[loan["id"]]["debt"]) == Decimal(LOAN_AMOUNT)
    assert _d(accounts[loan["id"]]["balance"]) == -Decimal(LOAN_AMOUNT)
    # Общий баланс (сумма балансов счетов) = 26 000 − 100 000
    total = sum((_d(account["balance"]) for account in accounts.values()), Decimal("0.00"))
    assert total == Decimal("-74000.00")

    # Выдача остаётся в списке операций, но не в суммах
    listed = client.get(
        f"{BASE}/transactions", params={"accountId": cash["id"]}, headers=auth_headers
    )
    assert listed.status_code == 200, listed.text
    data = listed.json()
    assert any(tx["source"] == "credit_disbursement" for tx in data["items"])
    assert _d(data["sumIncome"]) == Decimal("30000.00")
    assert _d(data["sumExpense"]) == Decimal("4000.00")

    # Сводка: доходы/расходы/баланс — без выдачи
    summary = client.get(f"{BASE}/reports/summary", headers=auth_headers)
    assert summary.status_code == 200, summary.text
    assert _d(summary.json()["income"]) == Decimal("30000.00")
    assert _d(summary.json()["expense"]) == Decimal("4000.00")
    assert _d(summary.json()["balance"]) == Decimal("26000.00")
