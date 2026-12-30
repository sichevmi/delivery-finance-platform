import { ArrowRight, CalendarClock, Trash2, TrendingDown, TrendingUp, Wallet } from "lucide-react";
import type { LucideIcon } from "lucide-react";
import { useCallback, useEffect, useMemo, useState } from "react";
import { Link } from "react-router-dom";
import {
  Area,
  AreaChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { toast } from "sonner";
import * as api from "../../api/accounting";
import type {
  Account,
  Category,
  CategoryReport,
  CreditUpcoming,
  DailyReport,
  ReportSummary,
  SplitUpcoming,
  Transaction,
  TransactionList,
} from "../../api/accounting";
import { ApiError } from "../../api/client";
import { CategoryIcon } from "../../components/CategoryIcon";
import { LockedActionButton } from "../../components/LockedActionButton";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Progress } from "@/components/ui/progress";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { Skeleton } from "@/components/ui/skeleton";
import { cn } from "@/lib/utils";
import {
  eachDayIso,
  formatCompact,
  formatDayMonth,
  formatDayShort,
  formatMoney,
  monthStartIso,
  todayIso,
  yearStartIso,
} from "../../utils/format";

type PeriodKey = "month" | "year" | "all";

const PERIODS: { value: PeriodKey; label: string }[] = [
  { value: "month", label: "Месяц" },
  { value: "year", label: "Год" },
  { value: "all", label: "Всё время" },
];

const TOP_CATEGORIES_LIMIT = 5;
const RECENT_LIMIT = 5;
/** Сколько ближайших дат платежей по сплиту показываем на дашборде. */
const UPCOMING_LIMIT = 6;

/** Операции, созданные сплитом, кредитом или бонусами: удаляются только в своём разделе. */
function isLockedTransaction(transaction: Transaction): boolean {
  return (
    transaction.source === "split_purchase" ||
    transaction.source === "split_payment" ||
    transaction.source === "credit_disbursement" ||
    transaction.source === "credit_payment" ||
    transaction.source === "credit_interest" ||
    transaction.source === "bonus_spend" ||
    transaction.source === "bonus_redemption"
  );
}

/** Операция создана кредитом (выдача, основной долг, проценты). */
function isCreditSource(transaction: Transaction): boolean {
  return transaction.source.startsWith("credit_");
}

/** Операция бонусной программы (оплата баллами или вывод кэшбэка). */
function isBonusSource(transaction: Transaction): boolean {
  return transaction.source === "bonus_spend" || transaction.source === "bonus_redemption";
}

const SPLIT_DELETE_LOCKED =
  "Операция связана со сплитом — удаление изменит график платежей. Удалить покупку можно в разделе «Покупки в сплит» на странице сплит-счёта.";

const CREDIT_DELETE_LOCKED =
  "Операция создана кредитом — удаление изменит график платежей. Платежи по кредиту проводятся в разделе «Кредит» на странице счёта.";

const BONUS_DELETE_LOCKED =
  "Операция бонусной программы — удаление изменит баланс баллов. Списание баллов и вывод кэшбэка делаются в блоке «Кэшбэк» на странице карты.";

/** «1 платёж» / «3 платежа» / «5 платежей». */
function paymentsWord(count: number): string {
  const mod10 = count % 10;
  const mod100 = count % 100;
  if (mod10 === 1 && mod100 !== 11) return "платёж";
  if (mod10 >= 2 && mod10 <= 4 && (mod100 < 12 || mod100 > 14)) return "платежа";
  return "платежей";
}

// Цвет графика расходов — hex-аналог токена --sh-expense (index.css):
// в SVG-атрибутах fill var() поддерживается не всеми браузерами.
const EXPENSE_COLOR = "#ef4444";
const GRID_STROKE = "#e4e4e7";
const AXIS_TICK = { fontSize: 11, fill: "#71717a" };
const TOOLTIP_STYLE = {
  borderRadius: 12,
  border: "1px solid hsl(240 6% 90%)",
  fontSize: 12,
  boxShadow: "0 4px 12px rgb(0 0 0 / 0.06)",
};

/** Границы периода для запросов к отчётам (YYYY-MM-DD, UTC-даты backend). */
function periodBounds(period: PeriodKey): { dateFrom?: string; dateTo?: string } {
  if (period === "month") return { dateFrom: monthStartIso(), dateTo: todayIso() };
  if (period === "year") return { dateFrom: yearStartIso(), dateTo: todayIso() };
  return {};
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

export default function DashboardPage() {
  const [period, setPeriod] = useState<PeriodKey>("month");
  const [accounts, setAccounts] = useState<Account[]>([]);
  const [categories, setCategories] = useState<Category[]>([]);
  const [summary, setSummary] = useState<ReportSummary | null>(null);
  const [byCategory, setByCategory] = useState<CategoryReport | null>(null);
  const [daily, setDaily] = useState<DailyReport | null>(null);
  const [recent, setRecent] = useState<TransactionList | null>(null);
  const [upcoming, setUpcoming] = useState<SplitUpcoming | null>(null);
  const [upcomingCredit, setUpcomingCredit] = useState<CreditUpcoming | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [deletingId, setDeletingId] = useState<number | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    const { dateFrom, dateTo } = periodBounds(period);
    try {
      const [
        accountsData,
        categoriesData,
        summaryData,
        byCategoryData,
        dailyData,
        recentData,
        upcomingData,
        upcomingCreditData,
      ] = await Promise.all([
        api.getAccounts(),
        api.getCategories(),
        api.getReportSummary(dateFrom, dateTo),
        api.getReportByCategory("expense", dateFrom, dateTo),
        api.getReportDaily("expense", dateFrom, dateTo),
        api.getTransactions({ limit: RECENT_LIMIT }),
        api.getSplitUpcoming(undefined, UPCOMING_LIMIT),
        api.getCreditUpcoming(undefined, UPCOMING_LIMIT),
      ]);
      setAccounts(accountsData);
      setCategories(categoriesData);
      setSummary(summaryData);
      setByCategory(byCategoryData);
      setDaily(dailyData);
      setRecent(recentData);
      setUpcoming(upcomingData);
      setUpcomingCredit(upcomingCreditData);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Не удалось загрузить дашборд");
    } finally {
      setLoading(false);
    }
  }, [period]);

  useEffect(() => {
    void load();
  }, [load]);

  const handleDelete = async (id: number) => {
    if (!window.confirm("Удалить операцию?")) return;
    setDeletingId(id);
    setError(null);
    try {
      await api.deleteTransaction(id);
      toast.success("Операция удалена");
      await load();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Не удалось удалить операцию");
    } finally {
      setDeletingId(null);
    }
  };

  const categoryMap = useMemo(() => new Map(categories.map((c) => [c.id, c])), [categories]);
  const accountMap = useMemo(() => new Map(accounts.map((a) => [a.id, a])), [accounts]);

  const totalBalance = useMemo(
    () => accounts.reduce((sum, account) => sum + Number(account.balance), 0),
    [accounts],
  );

  const topCategories = useMemo(() => {
    const items = (byCategory?.items ?? []).slice(0, TOP_CATEGORIES_LIMIT);
    const max = Math.max(1, ...items.map((item) => Number(item.amount)));
    return items.map((item) => {
      const category = categoryMap.get(item.categoryId);
      return {
        id: item.categoryId,
        name: category?.name ?? item.name,
        icon: category?.icon ?? null,
        amount: item.amount,
        percent: Math.max(2, (Number(item.amount) / max) * 100),
        color: category?.color ?? null,
      };
    });
  }, [byCategory, categoryMap]);

  // Дни периода с нулями для пропусков (чтобы график был непрерывным)
  const dailySeries = useMemo(() => {
    const { dateFrom, dateTo } = periodBounds(period);
    const amounts = new Map(
      (daily?.items ?? []).map((point) => [point.date, Number(point.amount)]),
    );
    const dates =
      dateFrom && dateTo ? eachDayIso(dateFrom, dateTo) : (daily?.items ?? []).map((p) => p.date);
    return dates.map((date) => ({ date, amount: amounts.get(date) ?? 0 }));
  }, [daily, period]);

  const hasDailyData = (daily?.items.length ?? 0) > 0;

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="space-y-1">
          <h1 className="m-0 text-2xl font-semibold tracking-tight">Дашборд</h1>
          <p className="m-0 text-sm text-muted-foreground">
            Баланс, расходы за период и последние операции
          </p>
        </div>
        <Select value={period} onValueChange={(value) => setPeriod(value as PeriodKey)}>
          <SelectTrigger className="w-[170px]" aria-label="Период">
            <SelectValue />
          </SelectTrigger>
          <SelectContent>
            {PERIODS.map((item) => (
              <SelectItem key={item.value} value={item.value}>
                {item.label}
              </SelectItem>
            ))}
          </SelectContent>
        </Select>
      </div>

      {error && (
        <div
          role="alert"
          className="rounded-lg border border-destructive/40 bg-destructive/10 px-4 py-3 text-sm text-destructive"
        >
          {error}
        </div>
      )}

      {loading && !summary ? (
        <div className="space-y-4">
          <div className="grid gap-4 sm:grid-cols-3">
            {Array.from({ length: 3 }, (_, index) => (
              <Skeleton key={index} className="h-[116px] w-full rounded-lg" />
            ))}
          </div>
          <div className="grid gap-4 lg:grid-cols-2">
            <Skeleton className="h-[260px] w-full rounded-lg" />
            <Skeleton className="h-[260px] w-full rounded-lg" />
          </div>
        </div>
      ) : (
        <>
          <div className="grid gap-4 sm:grid-cols-3">
            <StatCard
              label="Баланс"
              value={`${formatMoney(totalBalance)} ₽`}
              hint="По всем счетам за всё время"
              Icon={Wallet}
            />
            <StatCard
              label="Доходы"
              value={`+${formatMoney(summary?.income ?? "0")} ₽`}
              hint="За выбранный период"
              Icon={TrendingUp}
              tone="income"
            />
            <StatCard
              label="Расходы"
              value={`−${formatMoney(summary?.expense ?? "0")} ₽`}
              hint="За выбранный период"
              Icon={TrendingDown}
              tone="expense"
            />
          </div>

          <div className="grid gap-4 lg:grid-cols-2">
            <Card>
              <CardHeader className="pb-4">
                <CardTitle className="text-base">Топ категорий</CardTitle>
                <CardDescription>Крупнейшие расходы за выбранный период</CardDescription>
              </CardHeader>
              <CardContent>
                {topCategories.length === 0 ? (
                  <div className="flex h-[180px] items-center justify-center rounded-md border border-dashed text-sm text-muted-foreground">
                    Расходов за период нет.
                  </div>
                ) : (
                  <div className="space-y-4">
                    {topCategories.map((item) => (
                      <div key={item.id} className="space-y-2">
                        <div className="flex items-center justify-between gap-3">
                          <span className="flex min-w-0 items-center gap-2.5">
                            <CategoryIcon
                              icon={item.icon}
                              color={item.color ?? undefined}
                              kind="expense"
                              size="sm"
                            />
                            <span className="truncate font-medium">{item.name}</span>
                          </span>
                          <span className="shrink-0 tabular-nums text-muted-foreground">
                            {formatMoney(item.amount)} ₽
                          </span>
                        </div>
                        <Progress
                          value={item.percent}
                          className="h-1.5"
                          indicatorStyle={item.color ? { backgroundColor: item.color } : undefined}
                          aria-label={`Доля ${item.name}`}
                        />
                      </div>
                    ))}
                  </div>
                )}
              </CardContent>
            </Card>

            <Card>
              <CardHeader className="flex-row flex-wrap items-start justify-between gap-3 space-y-0 pb-4">
                <div className="space-y-1">
                  <CardTitle className="text-base">Расходы по дням</CardTitle>
                  <CardDescription>Динамика за выбранный период</CardDescription>
                </div>
                <span className="pt-0.5 text-sm font-medium tabular-nums">
                  {formatMoney(daily?.total ?? "0")} ₽
                </span>
              </CardHeader>
              <CardContent>
                {!hasDailyData ? (
                  <div className="flex h-[180px] items-center justify-center rounded-md border border-dashed text-sm text-muted-foreground">
                    Расходов за период нет.
                  </div>
                ) : (
                  <div className="-ml-2">
                    <ResponsiveContainer width="100%" height={220}>
                      <AreaChart
                        data={dailySeries}
                        margin={{ top: 8, right: 8, left: 0, bottom: 0 }}
                      >
                        <defs>
                          <linearGradient id="dashExpenseFill" x1="0" y1="0" x2="0" y2="1">
                            <stop offset="0%" stopColor={EXPENSE_COLOR} stopOpacity={0.25} />
                            <stop offset="100%" stopColor={EXPENSE_COLOR} stopOpacity={0} />
                          </linearGradient>
                        </defs>
                        <CartesianGrid
                          strokeDasharray="3 3"
                          vertical={false}
                          stroke={GRID_STROKE}
                        />
                        <XAxis
                          dataKey="date"
                          tickLine={false}
                          axisLine={false}
                          minTickGap={24}
                          tick={AXIS_TICK}
                          tickFormatter={(value) => formatDayShort(String(value))}
                        />
                        <YAxis
                          width={64}
                          tickLine={false}
                          axisLine={false}
                          tick={AXIS_TICK}
                          tickFormatter={(value) => formatCompact(Number(value))}
                        />
                        <Tooltip
                          contentStyle={TOOLTIP_STYLE}
                          formatter={(value) =>
                            [`${formatMoney(Number(value))} ₽`, "Расходы"] as [string, string]
                          }
                          labelFormatter={(label) => formatDayMonth(String(label))}
                        />
                        <Area
                          type="monotone"
                          dataKey="amount"
                          name="expense"
                          stroke={EXPENSE_COLOR}
                          strokeWidth={2}
                          fill="url(#dashExpenseFill)"
                        />
                      </AreaChart>
                    </ResponsiveContainer>
                  </div>
                )}
              </CardContent>
            </Card>
          </div>

          <Card>
            <CardHeader className="flex-row flex-wrap items-start justify-between gap-3 space-y-0 pb-4">
              <div className="space-y-1">
                <CardTitle className="text-base">Ближайшие платежи по сплиту</CardTitle>
                <CardDescription>Сплит: сумма платежей по датам</CardDescription>
              </div>
              <span className="flex items-center gap-2 pt-0.5 text-sm font-medium tabular-nums">
                <CalendarClock size={16} className="text-muted-foreground" aria-hidden="true" />
                {formatMoney(upcoming?.total ?? "0")} ₽
              </span>
            </CardHeader>
            <CardContent>
              {!upcoming || upcoming.items.length === 0 ? (
                <div className="flex h-[120px] items-center justify-center rounded-md border border-dashed text-sm text-muted-foreground">
                  Запланированных платежей по сплиту нет.
                </div>
              ) : (
                <div className="grid gap-x-6 gap-y-1 sm:grid-cols-2">
                  {upcoming.items.map((item) => (
                    <div
                      key={item.date}
                      className="flex items-center justify-between gap-3 rounded-md px-2 py-1.5 hover:bg-muted/40"
                    >
                      <span className="flex min-w-0 items-center gap-2">
                        <span className="truncate">{formatDayMonth(item.date)}</span>
                        <span className="shrink-0 text-xs text-muted-foreground">
                          {item.count} {paymentsWord(item.count)}
                        </span>
                        {item.isOverdue && (
                          <Badge variant="destructive" className="text-xs">
                            Просрочено
                          </Badge>
                        )}
                      </span>
                      <span className="shrink-0 font-medium tabular-nums">
                        {formatMoney(item.amount)} ₽
                      </span>
                    </div>
                  ))}
                </div>
              )}
            </CardContent>
          </Card>

          <Card>
            <CardHeader className="flex-row flex-wrap items-start justify-between gap-3 space-y-0 pb-4">
              <div className="space-y-1">
                <CardTitle className="text-base">Ближайшие платежи по кредитам</CardTitle>
                <CardDescription>Кредит: платёж, основной долг и проценты по датам</CardDescription>
              </div>
              <span className="flex items-center gap-2 pt-0.5 text-sm font-medium tabular-nums">
                <CalendarClock size={16} className="text-muted-foreground" aria-hidden="true" />
                {formatMoney(upcomingCredit?.total ?? "0")} ₽
              </span>
            </CardHeader>
            <CardContent>
              {!upcomingCredit || upcomingCredit.items.length === 0 ? (
                <div className="flex h-[120px] items-center justify-center rounded-md border border-dashed text-sm text-muted-foreground">
                  Запланированных платежей по кредитам нет.
                </div>
              ) : (
                <>
                  <div className="grid gap-x-6 gap-y-1 sm:grid-cols-2">
                    {upcomingCredit.items.map((item) => (
                      <div
                        key={item.date}
                        className="flex items-center justify-between gap-3 rounded-md px-2 py-1.5 hover:bg-muted/40"
                      >
                        <span className="flex min-w-0 items-center gap-2">
                          <span className="truncate">{formatDayMonth(item.date)}</span>
                          <span className="shrink-0 text-xs text-muted-foreground">
                            {item.count} {paymentsWord(item.count)}
                          </span>
                          {item.isOverdue && (
                            <Badge variant="destructive" className="text-xs">
                              Просрочено
                            </Badge>
                          )}
                        </span>
                        <span className="shrink-0 text-right">
                          <span className="block font-medium tabular-nums">
                            {formatMoney(item.amount)} ₽
                          </span>
                          <span className="block text-xs tabular-nums text-muted-foreground">
                            долг {formatMoney(item.principal)} ₽ · проценты{" "}
                            {formatMoney(item.interest)} ₽
                          </span>
                        </span>
                      </div>
                    ))}
                  </div>
                  <p className="pt-3 text-xs text-muted-foreground">
                    Проценты в составе платежей: {formatMoney(upcomingCredit.totalInterest)} ₽
                  </p>
                </>
              )}
            </CardContent>
          </Card>

          <Card>
            <CardHeader className="flex-row flex-wrap items-start justify-between gap-3 space-y-0 pb-4">
              <div className="space-y-1">
                <CardTitle className="text-base">Последние операции</CardTitle>
                <CardDescription>Последние {RECENT_LIMIT} записей по всем счетам</CardDescription>
              </div>
              <Button asChild variant="ghost" size="sm" className="text-muted-foreground">
                <Link to="/accounting/transactions">
                  Все операции
                  <ArrowRight />
                </Link>
              </Button>
            </CardHeader>
            <CardContent>
              {!recent || recent.items.length === 0 ? (
                <div className="flex h-[180px] items-center justify-center rounded-md border border-dashed text-sm text-muted-foreground">
                  Операций пока нет.
                </div>
              ) : (
                <div className="divide-y">
                  {recent.items.map((transaction) => {
                    const category =
                      transaction.categoryId !== null
                        ? categoryMap.get(transaction.categoryId)
                        : undefined;
                    const account = accountMap.get(transaction.accountId);
                    const isTransfer = transaction.kind === "transfer";
                    const isIncome = transaction.kind === "income";
                    const locked = isLockedTransaction(transaction);
                    const transferTo =
                      transaction.toAccountId !== null
                        ? accountMap.get(transaction.toAccountId)
                        : undefined;
                    const title = isTransfer
                      ? `Перевод: ${account?.name ?? `#${transaction.accountId}`} → ${
                          transferTo?.name ?? `#${transaction.toAccountId}`
                        }`
                      : (category?.name ?? `#${transaction.categoryId}`);
                    const meta = [
                      formatDayMonth(transaction.occurredAt),
                      isTransfer ? null : account?.name,
                      transaction.comment || null,
                    ]
                      .filter(Boolean)
                      .join(" · ");
                    return (
                      <div
                        key={transaction.id}
                        className="flex items-center gap-3 py-3 first:pt-0 last:pb-0"
                      >
                        <CategoryIcon
                          icon={isTransfer ? "arrow-left-right" : category?.icon}
                          color={category?.color ?? undefined}
                          kind={transaction.kind}
                          size="md"
                        />
                        <div className="min-w-0 flex-1">
                          <div className="truncate font-medium">{title}</div>
                          <div className="truncate text-xs text-muted-foreground">{meta}</div>
                        </div>
                        <div
                          className={cn(
                            "shrink-0 font-medium tabular-nums",
                            isTransfer
                              ? "text-muted-foreground"
                              : isIncome
                                ? "text-income"
                                : "text-expense",
                          )}
                        >
                          {isTransfer ? "" : isIncome ? "+" : "−"}
                          {formatMoney(transaction.amount)} ₽
                        </div>
                        <LockedActionButton
                          variant="ghost"
                          size="icon"
                          className="shrink-0 text-muted-foreground hover:text-destructive"
                          lockedHint={
                            locked
                              ? isCreditSource(transaction)
                                ? CREDIT_DELETE_LOCKED
                                : isBonusSource(transaction)
                                  ? BONUS_DELETE_LOCKED
                                  : SPLIT_DELETE_LOCKED
                              : null
                          }
                          actionTitle="Удалить операцию"
                          aria-label="Удалить операцию"
                          disabled={deletingId === transaction.id}
                          onAction={() => void handleDelete(transaction.id)}
                        >
                          <Trash2 />
                        </LockedActionButton>
                      </div>
                    );
                  })}
                </div>
              )}
            </CardContent>
          </Card>
        </>
      )}
    </div>
  );
}
