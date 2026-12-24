import { useCallback, useEffect, useState } from "react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import * as api from "../../api/accounting";
import type { CategoryReport, Kind, MonthlyReport, ReportSummary } from "../../api/accounting";
import { ApiError } from "../../api/client";
import { formatCompact, formatMoney, monthStartIso, todayIso } from "../../utils/format";

// Палитра срезов синхронизирована с CSS-переменными --chart-1..5 (styles.css):
// в SVG-атрибутах fill var() поддерживается не всеми браузерами, поэтому hex.
const PIE_COLORS = ["#e76e50", "#2a9d90", "#274754", "#e8c468", "#f4a462", "#94a3b8"];
const INCOME_COLOR = "#1a9f61"; // --income
const EXPENSE_COLOR = "#d64545"; // --expense
const PIE_TOP_ITEMS = 5;

interface PieDatum {
  name: string;
  value: number;
}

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

  // Данные для графика по месяцам (Decimal-строки из API → числа)
  const monthlyData = (monthly?.months ?? []).map((point) => ({
    label: point.label,
    income: Number(point.income),
    expense: Number(point.expense),
  }));

  // Данные для круговой диаграммы по категориям: топ-5 + «Прочее»
  const pieData: PieDatum[] = (() => {
    const items = byCategory?.items ?? [];
    if (items.length <= PIE_TOP_ITEMS + 1) {
      return items.map((item) => ({ name: item.name, value: Number(item.amount) }));
    }
    const top = items
      .slice(0, PIE_TOP_ITEMS)
      .map((item) => ({ name: item.name, value: Number(item.amount) }));
    const rest = items
      .slice(PIE_TOP_ITEMS)
      .reduce((sum, item) => sum + Number(item.amount), 0);
    return [...top, { name: "Прочее", value: rest }];
  })();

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
          <div className="report-charts">
            <div className="pie-box">
              <ResponsiveContainer width="100%" height={220}>
                <PieChart>
                  <Pie
                    data={pieData}
                    dataKey="value"
                    nameKey="name"
                    innerRadius={52}
                    outerRadius={84}
                    paddingAngle={2}
                  >
                    {pieData.map((entry, index) => (
                      <Cell key={entry.name} fill={PIE_COLORS[index % PIE_COLORS.length]} />
                    ))}
                  </Pie>
                  <Tooltip
                    formatter={(value, name) =>
                      [formatMoney(Number(value)), String(name)] as [string, string]
                    }
                  />
                </PieChart>
              </ResponsiveContainer>
            </div>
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
          <div className="chart-box">
            <ResponsiveContainer width="100%" height={240}>
              <BarChart data={monthlyData} margin={{ top: 8, right: 8, left: 0, bottom: 0 }}>
                <CartesianGrid strokeDasharray="3 3" vertical={false} stroke="#e6eaf2" />
                <XAxis
                  dataKey="label"
                  tickLine={false}
                  axisLine={false}
                  tick={{ fontSize: 11, fill: "#6b7488" }}
                />
                <YAxis
                  width={64}
                  tickLine={false}
                  axisLine={false}
                  tick={{ fontSize: 11, fill: "#6b7488" }}
                  tickFormatter={(value) => formatCompact(Number(value))}
                />
                <Tooltip
                  formatter={(value, name) =>
                    [
                      formatMoney(Number(value)),
                      name === "income" ? "Доходы" : "Расходы",
                    ] as [string, string]
                  }
                />
                <Bar
                  dataKey="income"
                  name="income"
                  fill={INCOME_COLOR}
                  radius={[3, 3, 0, 0]}
                  maxBarSize={14}
                />
                <Bar
                  dataKey="expense"
                  name="expense"
                  fill={EXPENSE_COLOR}
                  radius={[3, 3, 0, 0]}
                  maxBarSize={14}
                />
              </BarChart>
            </ResponsiveContainer>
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
