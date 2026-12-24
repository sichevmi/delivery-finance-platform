import { useCallback, useEffect, useMemo, useState } from "react";
import type { FormEvent } from "react";
import { Link } from "react-router-dom";
import * as api from "../../api/accounting";
import type { Category, Kind, TransactionList } from "../../api/accounting";
import { ApiError } from "../../api/client";
import { formatMoney, nowLocalInput } from "../../utils/format";

const PAGE_SIZE = 100;

interface Filters {
  dateFrom: string;
  dateTo: string;
  kind: Kind | "";
  categoryId: string;
  accountId: string;
  q: string;
}

const EMPTY_FILTERS: Filters = {
  dateFrom: "",
  dateTo: "",
  kind: "",
  categoryId: "",
  accountId: "",
  q: "",
};

export default function TransactionsPage() {
  const [accounts, setAccounts] = useState<api.Account[]>([]);
  const [categories, setCategories] = useState<Category[]>([]);
  const [refsLoaded, setRefsLoaded] = useState(false);

  const [filters, setFilters] = useState<Filters>(EMPTY_FILTERS);
  const [data, setData] = useState<TransactionList | null>(null);
  const [loading, setLoading] = useState(true);
  const [loadingMore, setLoadingMore] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const [formKind, setFormKind] = useState<Kind>("expense");
  const [formCategoryId, setFormCategoryId] = useState("");
  const [formAccountId, setFormAccountId] = useState("");
  const [formAmount, setFormAmount] = useState("");
  const [formOccurredAt, setFormOccurredAt] = useState(() => nowLocalInput());
  const [formComment, setFormComment] = useState("");
  const [saving, setSaving] = useState(false);

  // Справочники: счета и категории (GET /categories лениво создаёт дефолтные)
  useEffect(() => {
    let cancelled = false;
    (async () => {
      try {
        const [accountsData, categoriesData] = await Promise.all([
          api.getAccounts(),
          api.getCategories(),
        ]);
        if (cancelled) return;
        setAccounts(accountsData);
        setCategories(categoriesData);
        setFormAccountId((prev) => prev || (accountsData[0] ? String(accountsData[0].id) : ""));
      } catch (err) {
        if (!cancelled) {
          setError(err instanceof ApiError ? err.message : "Не удалось загрузить справочники");
        }
      } finally {
        if (!cancelled) setRefsLoaded(true);
      }
    })();
    return () => {
      cancelled = true;
    };
  }, []);

  const categoryMap = useMemo(
    () => new Map(categories.map((c) => [c.id, c])),
    [categories],
  );
  const accountMap = useMemo(() => new Map(accounts.map((a) => [a.id, a])), [accounts]);

  const formCategories = useMemo(
    () => categories.filter((c) => c.kind === formKind && !c.isArchived),
    [categories, formKind],
  );

  // При смене типа операции выбираем первую подходящую категорию
  useEffect(() => {
    if (formCategories.length === 0) {
      setFormCategoryId("");
      return;
    }
    setFormCategoryId((prev) =>
      formCategories.some((c) => String(c.id) === prev) ? prev : String(formCategories[0].id),
    );
  }, [formCategories]);

  const buildFilters = useCallback(
    (): api.TransactionFilters => ({
      dateFrom: filters.dateFrom || undefined,
      dateTo: filters.dateTo || undefined,
      kind: filters.kind || undefined,
      categoryId: filters.categoryId ? Number(filters.categoryId) : undefined,
      accountId: filters.accountId ? Number(filters.accountId) : undefined,
      q: filters.q.trim() || undefined,
    }),
    [filters],
  );

  const loadTransactions = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      setData(await api.getTransactions({ ...buildFilters(), limit: PAGE_SIZE, offset: 0 }));
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Не удалось загрузить операции");
    } finally {
      setLoading(false);
    }
  }, [buildFilters]);

  useEffect(() => {
    void loadTransactions();
  }, [loadTransactions]);

  const handleLoadMore = async () => {
    if (!data) return;
    setLoadingMore(true);
    setError(null);
    try {
      const next = await api.getTransactions({
        ...buildFilters(),
        limit: PAGE_SIZE,
        offset: data.items.length,
      });
      setData({ ...next, items: [...data.items, ...next.items] });
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Не удалось загрузить операции");
    } finally {
      setLoadingMore(false);
    }
  };

  const handleCreate = async (event: FormEvent) => {
    event.preventDefault();
    setError(null);
    const amount = Number(formAmount.replace(",", "."));
    if (!formAccountId) {
      setError("Сначала создайте счёт");
      return;
    }
    if (!formCategoryId) {
      setError("Выберите категорию");
      return;
    }
    if (!Number.isFinite(amount) || amount <= 0) {
      setError("Сумма должна быть больше нуля");
      return;
    }
    setSaving(true);
    try {
      const occurredAt = formOccurredAt.length === 16 ? `${formOccurredAt}:00` : formOccurredAt;
      await api.createTransaction({
        accountId: Number(formAccountId),
        categoryId: Number(formCategoryId),
        amount: amount.toFixed(2),
        occurredAt,
        comment: formComment.trim() || null,
      });
      setFormAmount("");
      setFormComment("");
      setFormOccurredAt(nowLocalInput());
      await loadTransactions();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Не удалось сохранить операцию");
    } finally {
      setSaving(false);
    }
  };

  const handleDelete = async (id: number) => {
    if (!window.confirm("Удалить операцию?")) return;
    setError(null);
    try {
      await api.deleteTransaction(id);
      await loadTransactions();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Не удалось удалить операцию");
    }
  };

  const setFilter = (patch: Partial<Filters>) => setFilters((prev) => ({ ...prev, ...patch }));

  return (
    <div>
      <div className="page-head">
        <h1>Операции</h1>
        <button type="button" className="btn" onClick={() => void loadTransactions()}>
          Обновить
        </button>
      </div>

      {refsLoaded && accounts.length === 0 && (
        <div className="alert alert--info">
          Чтобы добавить операцию, сначала создайте счёт на странице{" "}
          <Link to="/accounting/accounts">Счета</Link>.
        </div>
      )}

      <form className="card form-grid" onSubmit={handleCreate}>
        <label className="field">
          <span>Тип</span>
          <select value={formKind} onChange={(e) => setFormKind(e.target.value as Kind)}>
            <option value="expense">Расход</option>
            <option value="income">Доход</option>
          </select>
        </label>
        <label className="field">
          <span>Категория</span>
          <select
            value={formCategoryId}
            onChange={(e) => setFormCategoryId(e.target.value)}
            disabled={formCategories.length === 0}
          >
            {formCategories.map((category) => (
              <option key={category.id} value={category.id}>
                {category.icon ? `${category.icon} ` : ""}
                {category.name}
              </option>
            ))}
          </select>
        </label>
        <label className="field">
          <span>Счёт</span>
          <select
            value={formAccountId}
            onChange={(e) => setFormAccountId(e.target.value)}
            disabled={accounts.length === 0}
          >
            {accounts.length === 0 && <option value="">Нет счетов</option>}
            {accounts.map((account) => (
              <option key={account.id} value={account.id}>
                {account.name}
              </option>
            ))}
          </select>
        </label>
        <label className="field">
          <span>Сумма</span>
          <input
            required
            type="number"
            step="0.01"
            min="0.01"
            placeholder="0.00"
            value={formAmount}
            onChange={(e) => setFormAmount(e.target.value)}
          />
        </label>
        <label className="field">
          <span>Дата и время</span>
          <input
            required
            type="datetime-local"
            value={formOccurredAt}
            onChange={(e) => setFormOccurredAt(e.target.value)}
          />
        </label>
        <label className="field">
          <span>Комментарий</span>
          <input
            maxLength={500}
            placeholder="Необязательно"
            value={formComment}
            onChange={(e) => setFormComment(e.target.value)}
          />
        </label>
        <button
          type="submit"
          className="btn btn--primary"
          disabled={saving || accounts.length === 0}
        >
          {saving ? "Сохраняем…" : "Добавить"}
        </button>
      </form>

      <div className="card">
        <h2>Фильтры</h2>
        <div className="filters">
          <label className="field">
            <span>С даты</span>
            <input
              type="date"
              value={filters.dateFrom}
              onChange={(e) => setFilter({ dateFrom: e.target.value })}
            />
          </label>
          <label className="field">
            <span>По дату</span>
            <input
              type="date"
              value={filters.dateTo}
              onChange={(e) => setFilter({ dateTo: e.target.value })}
            />
          </label>
          <label className="field">
            <span>Тип</span>
            <select
              value={filters.kind}
              onChange={(e) => setFilter({ kind: e.target.value as Kind | "" })}
            >
              <option value="">Все</option>
              <option value="income">Доходы</option>
              <option value="expense">Расходы</option>
            </select>
          </label>
          <label className="field">
            <span>Категория</span>
            <select
              value={filters.categoryId}
              onChange={(e) => setFilter({ categoryId: e.target.value })}
            >
              <option value="">Все</option>
              {categories.map((category) => (
                <option key={category.id} value={category.id}>
                  {category.icon ? `${category.icon} ` : ""}
                  {category.name}
                </option>
              ))}
            </select>
          </label>
          <label className="field">
            <span>Счёт</span>
            <select
              value={filters.accountId}
              onChange={(e) => setFilter({ accountId: e.target.value })}
            >
              <option value="">Все</option>
              {accounts.map((account) => (
                <option key={account.id} value={account.id}>
                  {account.name}
                </option>
              ))}
            </select>
          </label>
          <label className="field">
            <span>Поиск по комментарию</span>
            <input
              placeholder="например, продукты"
              value={filters.q}
              onChange={(e) => setFilter({ q: e.target.value })}
            />
          </label>
          <button type="button" className="btn" onClick={() => setFilters(EMPTY_FILTERS)}>
            Сбросить
          </button>
        </div>
      </div>

      {error && <div className="alert alert--error">{error}</div>}

      {data && (
        <div className="tiles">
          <div className="tile">
            <div className="tile-title">Доходы за период</div>
            <div className="tile-value amount-income">+{formatMoney(data.sumIncome)}</div>
          </div>
          <div className="tile">
            <div className="tile-title">Расходы за период</div>
            <div className="tile-value amount-expense">−{formatMoney(data.sumExpense)}</div>
          </div>
          <div className="tile">
            <div className="tile-title">Итого</div>
            <div className="tile-value">
              {formatMoney(Number(data.sumIncome) - Number(data.sumExpense))}
            </div>
          </div>
        </div>
      )}

      <div className="card table-wrap">
        {loading ? (
          <div className="empty">Загрузка…</div>
        ) : !data || data.items.length === 0 ? (
          <div className="empty">Операций нет.</div>
        ) : (
          <>
            <table>
              <thead>
                <tr>
                  <th>Дата</th>
                  <th>Тип</th>
                  <th>Категория</th>
                  <th>Счёт</th>
                  <th className="num">Сумма</th>
                  <th>Комментарий</th>
                  <th />
                </tr>
              </thead>
              <tbody>
                {data.items.map((transaction) => {
                  const category = categoryMap.get(transaction.categoryId);
                  const account = accountMap.get(transaction.accountId);
                  const isIncome = transaction.kind === "income";
                  return (
                    <tr key={transaction.id}>
                      <td>{transaction.occurredAt.replace("T", " ").slice(0, 16)}</td>
                      <td>
                        <span className={`kind-badge kind-badge--${transaction.kind}`}>
                          {isIncome ? "Доход" : "Расход"}
                        </span>
                      </td>
                      <td>
                        {category?.icon ? `${category.icon} ` : ""}
                        {category?.name ?? `#${transaction.categoryId}`}
                      </td>
                      <td>{account?.name ?? `#${transaction.accountId}`}</td>
                      <td className={`num ${isIncome ? "amount-income" : "amount-expense"}`}>
                        {isIncome ? "+" : "−"}
                        {formatMoney(transaction.amount)}
                      </td>
                      <td className="comment-cell">{transaction.comment || "—"}</td>
                      <td>
                        <button
                          type="button"
                          className="btn btn--small btn--danger"
                          onClick={() => handleDelete(transaction.id)}
                        >
                          Удалить
                        </button>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
            <div className="table-footer">
              <span className="muted">
                Показано {data.items.length} из {data.total}
              </span>
              {data.items.length < data.total && (
                <button
                  type="button"
                  className="btn btn--small"
                  disabled={loadingMore}
                  onClick={() => void handleLoadMore()}
                >
                  {loadingMore ? "Загружаем…" : "Показать ещё"}
                </button>
              )}
            </div>
          </>
        )}
      </div>
    </div>
  );
}
