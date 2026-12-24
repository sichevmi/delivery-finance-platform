import { useCallback, useEffect, useState } from "react";
import * as api from "../../api/accounting";
import type { CategoryReport, Kind, MonthlyReport, ReportSummary } from "../../api/accounting";
import { ApiError } from "../../api/client";
import { formatMoney, monthStartIso, todayIso } from "../../utils/format";

export default function ReportsPage() {
  const [dateFrom, setDateFrom] = useState(monthStartIso());
  const [dateTo, setDateTo] = useState(todayIso());
  const [kind, setKind] = useState<Kind>("expense");
  const [year, setYear] = useState(() => new Date().getFullYear());

  const [summary, setSummary] = useState<ReportSummary | null>(null);
  const [byCategory, setByCategory] = useState<CategoryReport | null>(null);
  const [monthly, setMonthly] = useState<MonthlyReport | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const from = dateFrom || undefined;
      const to = dateTo || undefined;
      const [summaryData, byCategoryData, monthlyData] = await Promise.all([
        api.getReportSummary(from, to),
        api.getReportByCategory(kind, from, to),
        api.getReportMonthly(year),
      ]);
      setSummary(summaryData);
      setByCategory(byCategoryData);
      setMonthly(monthlyData);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Не удалось загрузить отчёты");
    } finally {
      setLoading(false);
    }
  }, [dateFrom, dateTo, kind, year]);

  useEffect(() => {
    void load();
  }, [load]);

  // Масштаб для столбцов помесячного графика
  const maxMonthly = monthly
    ? Math.max(
        1,
        ...monthly.months.map((point) => Math.max(Number(point.income), Number(point.expense))),
      )
    : 1;

  const barHeight = (value: string) => `${Math.max(1, (Number(value) / maxMonthly) * 100)}%`;

  return (
    <div>
      <div className="page-head">
        <h1>Отчёты</h1>
      </div>

      <div className="card filters">
        <label className="field">
          <span>С даты</span>
          <input type="date" value={dateFrom} onChange={(e) => setDateFrom(e.target.value)} />
        </label>
        <label className="field">
          <span>По дату</span>
          <input type="date" value={dateTo} onChange={(e) => setDateTo(e.target.value)} />
        </label>
        <label className="field">
          <span>Разрез по категориям</span>
          <select value={kind} onChange={(e) => setKind(e.target.value as Kind)}>
            <option value="expense">Расходы</option>
            <option value="income">Доходы</option>
          </select>
        </label>
        <label className="field">
          <span>Год графика</span>
          <input
            type="number"
            min={2000}
            max={2100}
            value={year}
            onChange={(e) => setYear(Number(e.target.value) || new Date().getFullYear())}
          />
        </label>
      </div>

      {error && <div className="alert alert--error">{error}</div>}

      {summary && (
        <div className="tiles">
          <div className="tile">
            <div className="tile-title">Доходы</div>
            <div className="tile-value amount-income">{formatMoney(summary.income)}</div>
          </div>
          <div className="tile">
            <div className="tile-title">Расходы</div>
            <div className="tile-value amount-expense">{formatMoney(summary.expense)}</div>
          </div>
          <div className="tile">
            <div className="tile-title">Баланс</div>
            <div className="tile-value">{formatMoney(summary.balance)}</div>
          </div>
          <div className="tile">
            <div className="tile-title">Операций</div>
            <div className="tile-value">{summary.transactionsCount}</div>
          </div>
        </div>
      )}

      <div className="card">
        <h2>
          {kind === "expense" ? "Расходы" : "Доходы"} по категориям
          {byCategory ? ` — всего ${formatMoney(byCategory.total)}` : ""}
        </h2>
        {loading ? (
          <div className="empty">Загрузка…</div>
        ) : !byCategory || byCategory.items.length === 0 ? (
          <div className="empty">За выбранный период операций нет.</div>
        ) : (
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Категория</th>
                  <th className="num">Сумма</th>
                  <th className="num">Доля</th>
                </tr>
              </thead>
              <tbody>
                {byCategory.items.map((item) => (
                  <tr key={item.categoryId}>
                    <td>{item.name}</td>
                    <td className="num">{formatMoney(item.amount)}</td>
                    <td className="num">{item.share.toFixed(2)}%</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>

      <div className="card">
        <h2>По месяцам за {monthly?.year ?? year}</h2>
        <div className="chart-legend">
          <span>
            <span className="legend-dot" style={{ background: "var(--income)" }} />
            Доходы
          </span>
          <span>
            <span className="legend-dot" style={{ background: "var(--expense)" }} />
            Расходы
          </span>
        </div>
        {loading ? (
          <div className="empty">Загрузка…</div>
        ) : !monthly ? (
          <div className="empty">Нет данных.</div>
        ) : (
          <div className="chart">
            {monthly.months.map((point) => (
              <div className="chart-col" key={point.month} title={`${point.label}: +${formatMoney(point.income)} / −${formatMoney(point.expense)}`}>
                <div className="chart-bars">
                  <div
                    className="chart-bar chart-bar--income"
                    style={{ height: barHeight(point.income) }}
                  />
                  <div
                    className="chart-bar chart-bar--expense"
                    style={{ height: barHeight(point.expense) }}
                  />
                </div>
                <div className="chart-label">{point.label}</div>
              </div>
            ))}
          </div>
        )}
        {monthly && (
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Месяц</th>
                  <th className="num">Доходы</th>
                  <th className="num">Расходы</th>
                  <th className="num">Баланс</th>
                </tr>
              </thead>
              <tbody>
                {monthly.months.map((point) => (
                  <tr key={point.month}>
                    <td>{point.label}</td>
                    <td className="num amount-income">{formatMoney(point.income)}</td>
                    <td className="num amount-expense">{formatMoney(point.expense)}</td>
                    <td className="num">{formatMoney(point.balance)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  );
}
