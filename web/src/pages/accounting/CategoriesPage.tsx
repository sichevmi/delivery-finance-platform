import { useCallback, useEffect, useState } from "react";
import type { FormEvent } from "react";
import * as api from "../../api/accounting";
import type { Category, Kind } from "../../api/accounting";
import { ApiError } from "../../api/client";

export default function CategoriesPage() {
  const [categories, setCategories] = useState<Category[]>([]);
  const [kindFilter, setKindFilter] = useState<Kind | "all">("all");
  const [includeArchived, setIncludeArchived] = useState(false);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [name, setName] = useState("");
  const [kind, setKind] = useState<Kind>("expense");
  const [icon, setIcon] = useState("");
  const [saving, setSaving] = useState(false);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const data = await api.getCategories(
        kindFilter === "all" ? undefined : kindFilter,
        includeArchived,
      );
      setCategories(data);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Не удалось загрузить категории");
    } finally {
      setLoading(false);
    }
  }, [kindFilter, includeArchived]);

  useEffect(() => {
    void load();
  }, [load]);

  const handleCreate = async (event: FormEvent) => {
    event.preventDefault();
    setSaving(true);
    setError(null);
    try {
      await api.createCategory({ name: name.trim(), kind, icon: icon.trim() || null });
      setName("");
      setIcon("");
      await load();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Не удалось создать категорию");
    } finally {
      setSaving(false);
    }
  };

  const handleToggleArchive = async (category: Category) => {
    setError(null);
    try {
      await api.updateCategory(category.id, { isArchived: !category.isArchived });
      await load();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Не удалось обновить категорию");
    }
  };

  const handleDelete = async (category: Category) => {
    if (!window.confirm(`Удалить категорию «${category.name}»?`)) return;
    setError(null);
    try {
      await api.deleteCategory(category.id);
      await load();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Не удалось удалить категорию");
    }
  };

  return (
    <div>
      <div className="page-head">
        <h1>Категории</h1>
        <div className="row-actions">
          <select
            value={kindFilter}
            onChange={(e) => setKindFilter(e.target.value as Kind | "all")}
            aria-label="Фильтр по типу"
          >
            <option value="all">Все типы</option>
            <option value="income">Доходы</option>
            <option value="expense">Расходы</option>
          </select>
          <label className="check-label">
            <input
              type="checkbox"
              checked={includeArchived}
              onChange={(e) => setIncludeArchived(e.target.checked)}
            />{" "}
            Архивные
          </label>
        </div>
      </div>

      <form className="card form-grid" onSubmit={handleCreate}>
        <label className="field">
          <span>Название</span>
          <input
            required
            maxLength={120}
            placeholder="Например, Кафе"
            value={name}
            onChange={(e) => setName(e.target.value)}
          />
        </label>
        <label className="field">
          <span>Тип</span>
          <select value={kind} onChange={(e) => setKind(e.target.value as Kind)}>
            <option value="expense">Расход</option>
            <option value="income">Доход</option>
          </select>
        </label>
        <label className="field">
          <span>Иконка (эмодзи)</span>
          <input
            maxLength={8}
            placeholder="🍕"
            value={icon}
            onChange={(e) => setIcon(e.target.value)}
          />
        </label>
        <button type="submit" className="btn btn--primary" disabled={saving}>
          {saving ? "Сохраняем…" : "Добавить категорию"}
        </button>
      </form>

      {error && <div className="alert alert--error">{error}</div>}

      <div className="card table-wrap">
        {loading ? (
          <div className="empty">Загрузка…</div>
        ) : categories.length === 0 ? (
          <div className="empty">Категорий нет.</div>
        ) : (
          <table>
            <thead>
              <tr>
                <th>Категория</th>
                <th>Тип</th>
                <th>Статус</th>
                <th />
              </tr>
            </thead>
            <tbody>
              {categories.map((category) => (
                <tr key={category.id}>
                  <td>
                    {category.icon ? `${category.icon} ` : ""}
                    {category.name}
                  </td>
                  <td>
                    <span className={`kind-badge kind-badge--${category.kind}`}>
                      {category.kind === "income" ? "Доход" : "Расход"}
                    </span>
                  </td>
                  <td>
                    {category.isArchived ? <span className="muted">В архиве</span> : "Активна"}
                  </td>
                  <td>
                    <div className="row-actions">
                      <button
                        type="button"
                        className="btn btn--small"
                        onClick={() => handleToggleArchive(category)}
                      >
                        {category.isArchived ? "Вернуть" : "В архив"}
                      </button>
                      <button
                        type="button"
                        className="btn btn--small btn--danger"
                        onClick={() => handleDelete(category)}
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
