import { useCallback, useEffect, useState } from "react";
import type { FormEvent } from "react";
import * as api from "../../api/accounting";
import type { Account, AccountType } from "../../api/accounting";
import { ApiError } from "../../api/client";
import { formatMoney } from "../../utils/format";

const ACCOUNT_TYPES: { value: AccountType; label: string }[] = [
  { value: "cash", label: "Наличные" },
  { value: "card", label: "Карта" },
  { value: "bank", label: "Банк" },
  { value: "savings", label: "Накопления" },
];

const TYPE_LABELS: Record<string, string> = Object.fromEntries(
  ACCOUNT_TYPES.map((item) => [item.value, item.label]),
);

export default function AccountsPage() {
  const [accounts, setAccounts] = useState<Account[]>([]);
  const [includeArchived, setIncludeArchived] = useState(false);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [name, setName] = useState("");
  const [type, setType] = useState<AccountType>("cash");
  const [initialBalance, setInitialBalance] = useState("0");
  const [saving, setSaving] = useState(false);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      setAccounts(await api.getAccounts(includeArchived));
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Не удалось загрузить счета");
    } finally {
      setLoading(false);
    }
  }, [includeArchived]);

  useEffect(() => {
    void load();
  }, [load]);

  const handleCreate = async (event: FormEvent) => {
    event.preventDefault();
    setSaving(true);
    setError(null);
    try {
      await api.createAccount({
        name: name.trim(),
        type,
        initialBalance: initialBalance || "0",
      });
      setName("");
      setType("cash");
      setInitialBalance("0");
      await load();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Не удалось создать счёт");
    } finally {
      setSaving(false);
    }
  };

  const handleToggleArchive = async (account: Account) => {
    setError(null);
    try {
      await api.updateAccount(account.id, { isArchived: !account.isArchived });
      await load();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Не удалось обновить счёт");
    }
  };

  const handleDelete = async (account: Account) => {
    if (!window.confirm(`Удалить счёт «${account.name}»?`)) return;
    setError(null);
    try {
      await api.deleteAccount(account.id);
      await load();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Не удалось удалить счёт");
    }
  };

  return (
    <div>
      <div className="page-head">
        <h1>Счета</h1>
        <label className="check-label">
          <input
            type="checkbox"
            checked={includeArchived}
            onChange={(e) => setIncludeArchived(e.target.checked)}
          />{" "}
          Показать архивные
        </label>
      </div>

      <form className="card form-grid" onSubmit={handleCreate}>
        <label className="field">
          <span>Название</span>
          <input
            required
            maxLength={120}
            placeholder="Например, Наличные"
            value={name}
            onChange={(e) => setName(e.target.value)}
          />
        </label>
        <label className="field">
          <span>Тип</span>
          <select value={type} onChange={(e) => setType(e.target.value as AccountType)}>
            {ACCOUNT_TYPES.map((item) => (
              <option key={item.value} value={item.value}>
                {item.label}
              </option>
            ))}
          </select>
        </label>
        <label className="field">
          <span>Начальный остаток</span>
          <input
            type="number"
            step="0.01"
            value={initialBalance}
            onChange={(e) => setInitialBalance(e.target.value)}
          />
        </label>
        <button type="submit" className="btn btn--primary" disabled={saving}>
          {saving ? "Сохраняем…" : "Добавить счёт"}
        </button>
      </form>

      {error && <div className="alert alert--error">{error}</div>}

      <div className="card table-wrap">
        {loading ? (
          <div className="empty">Загрузка…</div>
        ) : accounts.length === 0 ? (
          <div className="empty">Счетов пока нет — добавьте первый счёт в форме выше.</div>
        ) : (
          <table>
            <thead>
              <tr>
                <th>Название</th>
                <th>Тип</th>
                <th className="num">Начальный остаток</th>
                <th className="num">Текущий баланс</th>
                <th>Статус</th>
                <th />
              </tr>
            </thead>
            <tbody>
              {accounts.map((account) => (
                <tr key={account.id}>
                  <td>{account.name}</td>
                  <td>{TYPE_LABELS[account.type] || account.type}</td>
                  <td className="num">{formatMoney(account.initialBalance)}</td>
                  <td className="num">{formatMoney(account.balance)}</td>
                  <td>
                    {account.isArchived ? (
                      <span className="muted">В архиве</span>
                    ) : (
                      <span>Активен</span>
                    )}
                  </td>
                  <td>
                    <div className="row-actions">
                      <button
                        type="button"
                        className="btn btn--small"
                        onClick={() => handleToggleArchive(account)}
                      >
                        {account.isArchived ? "Вернуть" : "В архив"}
                      </button>
                      <button
                        type="button"
                        className="btn btn--small btn--danger"
                        onClick={() => handleDelete(account)}
                      >
                        Удалить
                      </button>
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>
    </div>
  );
}
