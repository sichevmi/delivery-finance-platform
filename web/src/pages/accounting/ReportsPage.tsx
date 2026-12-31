import { type LucideIcon, Receipt, Scale, TrendingDown, TrendingUp } from "lucide-react";
import { type ReactNode, useCallback, useEffect, useMemo, useState } from "react";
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
import type {
  CategoryReport,
  CategoryReportLevel,
  Kind,
  MonthlyReport,
  ReportSummary,
} from "../../api/accounting";
import { ApiError } from "../../api/client";
import { CATEGORY_COLORS, CategoryIcon } from "../../components/CategoryIcon";
import { CategoryTreeSelect } from "../../components/CategoryTreeSelect";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Progress } from "@/components/ui/progress";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { Skeleton } from "@/components/ui/skeleton";
import { Switch } from "@/components/ui/switch";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { cn } from "@/lib/utils";
import { formatCompact, formatMoney, monthStartIso, todayIso } from "../../utils/format";

// Цвета для recharts — hex-аналоги токенов --sh-income / --sh-expense (index.css):
// в SVG-атрибутах fill var() поддерживается не всеми браузерами.
const INCOME_COLOR = "#22c55e";
const EXPENSE_COLOR = "#ef4444";
// Цвет «Прочее», если у категории цвет не задан.
const REST_COLOR = "#94a3b8";
const PIE_TOP_ITEMS = 5;

const AXIS_TICK = { fontSize: 11, fill: "#71717a" };
const GRID_STROKE = "#e4e4e7";
const TOOLTIP_STYLE = {
  borderRadius: 12,
  border: "1px solid hsl(240 6% 90%)",
  fontSize: 12,
  boxShadow: "0 4px 12px rgb(0 0 0 / 0.06)",
};

interface PieDatum {
  name: string;
  value: number;
  color: string;
}

interface StatCardProps {
  label: string;
  value: string;
  hint: string;
  Icon: LucideIcon;
  tone?: "income" | "expense";
}

function StatCard({ label, value, hint, Icon, tone }: StatCardProps) {
  return (
    <Card>
      <CardContent className="flex items-start justify-between gap-3 p-5">
        <div className="min-w-0 space-y-1">
          <div className="text-sm text-muted-foreground">{label}</div>
          <div
            className={cn(
              "truncate text-2xl font-semibold tabular-nums tracking-tight",
              tone === "income" && "text-income",
              tone === "expense" && "text-expense",
            )}
          >
            {value}
          </div>
          <div className="text-xs text-muted-foreground">{hint}</div>
        </div>
        <span
          className={cn(
            "flex h-10 w-10 shrink-0 items-center justify-center rounded-md bg-muted text-muted-foreground",
            tone === "income" && "bg-income/10 text-income",
            tone === "expense" && "bg-expense/10 text-expense",
          )}
          aria-hidden="true"
        >
          <Icon size={20} />
        </span>
      </CardContent>
    </Card>
  );
}

function EmptyState({ children }: { children: ReactNode }) {
  return (
    <div className="flex h-[200px] items-center justify-center rounded-md border border-dashed text-sm text-muted-foreground">
      {children}
    </div>
  );
}

export default function ReportsPage() {
  const [dateFrom, setDateFrom] = useState(monthStartIso());
  const [dateTo, setDateTo] = useState(todayIso());
  const [kind, setKind] = useState<Kind>("expense");
  const [level, setLevel] = useState<CategoryReportLevel>("all");
  const [rootCategoryId, setRootCategoryId] = useState<number | null>(null);
  const [includeChildren, setIncludeChildren] = useState(true);
  const [year, setYear] = useState(() => new Date().getFullYear());

  const [summary, setSummary] = useState<ReportSummary | null>(null);
  const [byCategory, setByCategory] = useState<CategoryReport | null>(null);
  const [monthly, setMonthly] = useState<MonthlyReport | null>(null);
  const [categoryCatalog, setCategoryCatalog] = useState<
    Awaited<ReturnType<typeof api.getCategories>>
  >([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const from = dateFrom || undefined;
      const to = dateTo || undefined;
      const [summaryData, byCategoryData, monthlyData, categoriesData] = await Promise.all([
        api.getReportSummary(from, to),
        api.getReportByCategory(kind, from, to, {
          level,
          rootId: rootCategoryId,
          includeChildren,
        }),
        api.getReportMonthly(year),
        api.getCategories(undefined, true),
      ]);
      setSummary(summaryData);
      setByCategory(byCategoryData);
      setMonthly(monthlyData);
      setCategoryCatalog(categoriesData);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Не удалось загрузить отчёты");
    } finally {
      setLoading(false);
    }
  }, [dateFrom, dateTo, kind, year, level, rootCategoryId, includeChildren]);

  useEffect(() => {
    void load();
  }, [load]);

  // Каталог категорий (id → иконка/цвет) для таблицы и круговой диаграммы.
  // Архивные тоже включены: операции за прошлые периоды могут ссылаться на них.
  const categoryMap = useMemo(
    () => new Map(categoryCatalog.map((category) => [category.id, category])),
    [categoryCatalog],
  );

  const colorOf = useCallback(
    (categoryId: number, index: number): string => {
      const color = categoryMap.get(categoryId)?.color;
      return color || CATEGORY_COLORS[index % CATEGORY_COLORS.length];
    },
    [categoryMap],
  );

  // Данные для графика по месяцам (Decimal-строки из API → числа)
  const monthlyData = (monthly?.months ?? []).map((point) => ({
    label: point.label,
    income: Number(point.income),
    expense: Number(point.expense),
  }));

  // Данные для круговой диаграммы по категориям: топ-5 + «Прочее»
  const pieData: PieDatum[] = useMemo(() => {
    const items = byCategory?.items ?? [];
    const colored = items.map((item, index) => ({
      name: item.name,
      value: Number(item.amount),
      color: colorOf(item.categoryId, index),
    }));
    if (colored.length <= PIE_TOP_ITEMS + 1) return colored;
    const top = colored.slice(0, PIE_TOP_ITEMS);
    const rest = colored.slice(PIE_TOP_ITEMS).reduce((sum, item) => sum + item.value, 0);
    return [...top, { name: "Прочее", value: rest, color: REST_COLOR }];
  }, [byCategory, colorOf]);

  const hasCategories = (byCategory?.items.length ?? 0) > 0;

  // Подпись выбранного среза: ветка корневой категории, детализация и учёт подкатегорий.
  const rootCategory = rootCategoryId != null ? (categoryMap.get(rootCategoryId) ?? null) : null;
  const scopeParts: string[] = [];
  if (rootCategory) scopeParts.push(`ветка «${rootCategory.name}»`);
  if (level === "parent") scopeParts.push("агрегация в родительские категории");
  if (!includeChildren) scopeParts.push("без подкатегорий");
  const scopeNote = scopeParts.join(" · ");

  return (
    <div className="space-y-6">
      <header className="space-y-1">
        <h1 className="m-0 text-2xl font-semibold tracking-tight">Отчёты</h1>
        <p className="text-sm text-muted-foreground">
          Доходы, расходы и структура трат за выбранный период
        </p>
      </header>

      <Card>
        <CardContent className="grid gap-4 p-5 sm:grid-cols-2 xl:grid-cols-4">
          <div className="space-y-1.5">
            <Label htmlFor="report-from" className="text-xs text-muted-foreground">
              С даты
            </Label>
            <Input
              id="report-from"
              type="date"
              value={dateFrom}
              onChange={(e) => setDateFrom(e.target.value)}
            />
          </div>
          <div className="space-y-1.5">
            <Label htmlFor="report-to" className="text-xs text-muted-foreground">
              По дату
            </Label>
            <Input
              id="report-to"
              type="date"
              value={dateTo}
              onChange={(e) => setDateTo(e.target.value)}
            />
          </div>
          <div className="space-y-1.5">
            <Label className="text-xs text-muted-foreground">Разрез по категориям</Label>
            <Select
              value={kind}
              onValueChange={(value) => {
                setKind(value as Kind);
                // Корневая категория относится к прежнему виду — сбрасываем выбор.
                setRootCategoryId(null);
              }}
            >
              <SelectTrigger aria-label="Разрез по категориям">
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                <SelectItem value="expense">Расходы</SelectItem>
                <SelectItem value="income">Доходы</SelectItem>
              </SelectContent>
            </Select>
          </div>
          <div className="space-y-1.5">
            <Label htmlFor="report-year" className="text-xs text-muted-foreground">
              Год графика
            </Label>
            <Input
              id="report-year"
              type="number"
              min={2000}
              max={2100}
              value={year}
              onChange={(e) => setYear(Number(e.target.value) || new Date().getFullYear())}
            />
          </div>
          <div className="col-span-full grid gap-4 border-t pt-4 sm:grid-cols-2 xl:grid-cols-4">
            <div className="space-y-1.5">
              <Label className="text-xs text-muted-foreground">Детализация</Label>
              <Select
                value={level}
                onValueChange={(value) => setLevel(value as CategoryReportLevel)}
              >
                <SelectTrigger aria-label="Детализация по категориям">
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  <SelectItem value="all">Все категории</SelectItem>
                  <SelectItem value="parent">Только родительские</SelectItem>
                </SelectContent>
              </Select>
            </div>
            <div className="space-y-1.5">
              <Label htmlFor="report-root" className="text-xs text-muted-foreground">
                Корневая категория
              </Label>
              <CategoryTreeSelect
                id="report-root"
                categories={categoryCatalog}
                kind={kind}
                includeArchived
                value={rootCategoryId}
                onChange={setRootCategoryId}
                allowClear
                clearLabel="Все категории"
                placeholder="Все категории"
                ariaLabel="Корневая категория отчёта"
              />
            </div>
            <div className="space-y-1.5">
              <Label className="text-xs text-muted-foreground">Подкатегории</Label>
              <div className="flex h-9 items-center gap-2">
                <Switch
                  id="report-children"
                  checked={includeChildren}
                  onCheckedChange={setIncludeChildren}
                />
                <Label htmlFor="report-children" className="font-normal text-muted-foreground">
                  Учитывать подкатегории
                </Label>
              </div>
            </div>
          </div>
        </CardContent>
      </Card>

      {error && (
        <div
          role="alert"
          className="rounded-md border border-destructive/30 bg-destructive/10 px-4 py-3 text-sm text-destructive"
        >
          {error}
        </div>
      )}

      {summary && (
        <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
          <StatCard
            label="Доходы"
            value={`+${formatMoney(summary.income)} ₽`}
            hint="За выбранный период"
            Icon={TrendingUp}
            tone="income"
          />
          <StatCard
            label="Расходы"
            value={`−${formatMoney(summary.expense)} ₽`}
            hint="За выбранный период"
            Icon={TrendingDown}
            tone="expense"
          />
          <StatCard
            label="Баланс"
            value={`${formatMoney(summary.balance)} ₽`}
            hint="Доходы минус расходы"
            Icon={Scale}
          />
          <StatCard
            label="Операций"
            value={String(summary.transactionsCount)}
            hint="За выбранный период"
            Icon={Receipt}
          />
        </div>
      )}

      <Card>
        <CardHeader className="pb-4">
          <CardTitle className="text-base">
            {kind === "expense" ? "Расходы" : "Доходы"} по категориям
          </CardTitle>
          <CardDescription>
            {hasCategories && byCategory
              ? `Всего ${formatMoney(byCategory.total)} ₽ за период`
              : "Структура за выбранный период"}
            {scopeNote ? ` · ${scopeNote}` : ""}
          </CardDescription>
        </CardHeader>
        <CardContent>
          {loading && !byCategory ? (
            <div className="grid items-center gap-6 lg:grid-cols-[280px_1fr]">
              <Skeleton className="mx-auto h-[200px] w-[200px] rounded-full" />
              <div className="space-y-3">
                {Array.from({ length: 4 }, (_, index) => (
                  <Skeleton key={index} className="h-9 w-full" />
                ))}
              </div>
            </div>
          ) : !hasCategories ? (
            <EmptyState>За выбранный период операций нет.</EmptyState>
          ) : (
            <div className="grid items-center gap-6 lg:grid-cols-[280px_1fr]">
              <div className="mx-auto h-[220px] w-full max-w-[280px]">
                <ResponsiveContainer width="100%" height={220}>
                  <PieChart>
                    <Pie
                      data={pieData}
                      dataKey="value"
                      nameKey="name"
                      innerRadius={56}
                      outerRadius={88}
                      paddingAngle={2}
                      strokeWidth={0}
                    >
                      {pieData.map((entry) => (
                        <Cell key={entry.name} fill={entry.color} />
                      ))}
                    </Pie>
                    <Tooltip
                      contentStyle={TOOLTIP_STYLE}
                      formatter={(value, name) =>
                        [`${formatMoney(Number(value))} ₽`, String(name)] as [string, string]
                      }
                    />
                  </PieChart>
                </ResponsiveContainer>
              </div>

              <Table>
                <TableHeader>
                  <TableRow className="hover:bg-transparent">
                    <TableHead>Категория</TableHead>
                    <TableHead className="text-right">Сумма</TableHead>
                    <TableHead className="text-right">Доля</TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {byCategory?.items.map((item, index) => {
                    const color = colorOf(item.categoryId, index);
                    const category = categoryMap.get(item.categoryId);
                    return (
                      <TableRow key={item.categoryId}>
                        <TableCell>
                          <div className="flex items-center gap-2.5">
                            <CategoryIcon
                              icon={category?.icon}
                              color={color}
                              kind={kind}
                              size="sm"
                            />
                            <span className="font-medium">{item.name}</span>
                          </div>
                        </TableCell>
                        <TableCell className="text-right font-medium tabular-nums">
                          {formatMoney(item.amount)} ₽
                        </TableCell>
                        <TableCell>
                          <div className="flex items-center justify-end gap-3">
                            <Progress
                              value={item.share}
                              className="h-1.5 w-24"
                              indicatorStyle={{ backgroundColor: color }}
                              aria-label={`Доля ${item.name}`}
                            />
                            <span className="w-14 text-right tabular-nums text-muted-foreground">
                              {item.share.toFixed(2)}%
                            </span>
                          </div>
                        </TableCell>
                      </TableRow>
                    );
                  })}
                </TableBody>
              </Table>
            </div>
          )}
        </CardContent>
      </Card>

      <Card>
        <CardHeader className="flex-row flex-wrap items-start justify-between gap-3 space-y-0 pb-4">
          <div className="space-y-1">
            <CardTitle className="text-base">По месяцам за {monthly?.year ?? year}</CardTitle>
            <CardDescription>Доходы и расходы по каждому месяцу года</CardDescription>
          </div>
          <div className="flex items-center gap-4 text-xs text-muted-foreground">
            <span className="flex items-center gap-1.5">
              <span className="h-2 w-2 rounded-full bg-income" aria-hidden="true" />
              Доходы
            </span>
            <span className="flex items-center gap-1.5">
              <span className="h-2 w-2 rounded-full bg-expense" aria-hidden="true" />
              Расходы
            </span>
          </div>
        </CardHeader>
        <CardContent className="space-y-6">
          {loading && !monthly ? (
            <Skeleton className="h-[240px] w-full" />
          ) : !monthly ? (
            <EmptyState>Нет данных.</EmptyState>
          ) : (
            <div className="h-[240px] w-full">
              <ResponsiveContainer width="100%" height={240}>
                <BarChart data={monthlyData} margin={{ top: 8, right: 8, left: 0, bottom: 0 }}>
                  <CartesianGrid strokeDasharray="3 3" vertical={false} stroke={GRID_STROKE} />
                  <XAxis dataKey="label" tickLine={false} axisLine={false} tick={AXIS_TICK} />
                  <YAxis
                    width={64}
                    tickLine={false}
                    axisLine={false}
                    tick={AXIS_TICK}
                    tickFormatter={(value) => formatCompact(Number(value))}
                  />
                  <Tooltip
                    contentStyle={TOOLTIP_STYLE}
                    cursor={{ fill: "rgb(0 0 0 / 0.04)" }}
                    formatter={(value, name) =>
                      [
                        `${formatMoney(Number(value))} ₽`,
                        name === "income" ? "Доходы" : "Расходы",
                      ] as [string, string]
                    }
                  />
                  <Bar
                    dataKey="income"
                    name="income"
                    fill={INCOME_COLOR}
                    radius={[4, 4, 0, 0]}
                    maxBarSize={14}
                  />
                  <Bar
                    dataKey="expense"
                    name="expense"
                    fill={EXPENSE_COLOR}
                    radius={[4, 4, 0, 0]}
                    maxBarSize={14}
                  />
                </BarChart>
              </ResponsiveContainer>
            </div>
          )}

          {monthly && (
            <Table>
              <TableHeader>
                <TableRow className="hover:bg-transparent">
                  <TableHead>Месяц</TableHead>
                  <TableHead className="text-right">Доходы</TableHead>
                  <TableHead className="text-right">Расходы</TableHead>
                  <TableHead className="text-right">Баланс</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {monthly.months.map((point) => (
                  <TableRow key={point.month}>
                    <TableCell className="font-medium">{point.label}</TableCell>
                    <TableCell className="text-right tabular-nums text-income">
                      {formatMoney(point.income)} ₽
                    </TableCell>
                    <TableCell className="text-right tabular-nums text-expense">
                      {formatMoney(point.expense)} ₽
                    </TableCell>
                    <TableCell className="text-right font-medium tabular-nums">
                      {formatMoney(point.balance)} ₽
                    </TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          )}
        </CardContent>
      </Card>
    </div>
  );
}
