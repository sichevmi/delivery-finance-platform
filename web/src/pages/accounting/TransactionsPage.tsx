import {
  type LucideIcon,
  Pencil,
  Plus,
  RefreshCw,
  Scale,
  Trash2,
  TrendingDown,
  TrendingUp,
} from "lucide-react";
import { useCallback, useEffect, useMemo, useState } from "react";
import type { FormEvent } from "react";
import { Link } from "react-router-dom";
import { toast } from "sonner";
import * as api from "../../api/accounting";
import type { Category, Kind, Transaction, TransactionList } from "../../api/accounting";
import { ApiError } from "../../api/client";
import { CategoryIcon } from "../../components/CategoryIcon";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { Skeleton } from "@/components/ui/skeleton";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { Tabs, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { cn } from "@/lib/utils";
import { formatDayMonth, formatMoney, nowLocalInput } from "../../utils/format";

const PAGE_SIZE = 100;
/** Значение «Все» для Radix Select (пустая строка зарезервирована под placeholder). */
const ALL = "all";

interface Filters {
  dateFrom: string;
  dateTo: string;
  kind: Kind | typeof ALL;
  categoryId: string; // ALL | String(id)
  accountId: string; // ALL | String(id)
  q: string;
}

const EMPTY_FILTERS: Filters = {
  dateFrom: "",
  dateTo: "",
  kind: ALL,
  categoryId: ALL,
  accountId: ALL,
  q: "",
};

/** «2026-12-25T14:30:00» → «25 декабря, 14:30». */
function formatOccurredAt(iso: string): string {
  const [datePart, timePart] = iso.split("T");
  const day = formatDayMonth(datePart);
  const time = timePart ? timePart.slice(0, 5) : "";
  return time ? `${day}, ${time}` : day;
}

function hasActiveFilters(filters: Filters): boolean {
  return (
    filters.dateFrom !== "" ||
    filters.dateTo !== "" ||
    filters.kind !== ALL ||
    filters.categoryId !== ALL ||
    filters.accountId !== ALL ||
    filters.q.trim() !== ""
  );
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

export default function TransactionsPage() {
  const [accounts, setAccounts] = useState<api.Account[]>([]);
  const [categories, setCategories] = useState<Category[]>([]);
  const [refsLoaded, setRefsLoaded] = useState(false);

  const [filters, setFilters] = useState<Filters>(EMPTY_FILTERS);
  const [data, setData] = useState<TransactionList | null>(null);
  const [loading, setLoading] = useState(true);
  const [loadingMore, setLoadingMore] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [deletingId, setDeletingId] = useState<number | null>(null);

  const [formOpen, setFormOpen] = useState(false);
  const [editingId, setEditingId] = useState<number | null>(null);
  const [formKind, setFormKind] = useState<Kind>("expense");
  const [formCategoryId, setFormCategoryId] = useState("");
  const [formAccountId, setFormAccountId] = useState("");
  const [formAmount, setFormAmount] = useState("");
  const [formOccurredAt, setFormOccurredAt] = useState(() => nowLocalInput());
  const [formComment, setFormComment] = useState("");
  const [formError, setFormError] = useState<string | null>(null);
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
      kind: filters.kind === ALL ? undefined : filters.kind,
      categoryId: filters.categoryId === ALL ? undefined : Number(filters.categoryId),
      accountId: filters.accountId === ALL ? undefined : Number(filters.accountId),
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

  const handleFormOpenChange = (next: boolean) => {
    setFormOpen(next);
    if (!next) {
      setFormError(null);
      setEditingId(null);
    }
  };

  const openCreate = () => {
    setEditingId(null);
    setFormError(null);
    setFormKind("expense");
    setFormAmount("");
    setFormComment("");
    setFormOccurredAt(nowLocalInput());
    setFormOpen(true);
  };

  /** Редактирование любой операции, включая начисления процентов (source=interest). */
  const openEdit = (transaction: Transaction) => {
    setEditingId(transaction.id);
    setFormError(null);
    setFormKind(transaction.kind);
    setFormCategoryId(String(transaction.categoryId));
    setFormAccountId(String(transaction.accountId));
    setFormAmount(String(transaction.amount));
    // «2026-01-25T00:00:00» → «2026-01-25T00:00» (формат datetime-local)
    setFormOccurredAt(transaction.occurredAt.slice(0, 16));
    setFormComment(transaction.comment ?? "");
    setFormOpen(true);
  };

  const handleSubmit = async (event: FormEvent) => {
    event.preventDefault();
    setFormError(null);
    const amount = Number(formAmount.replace(",", "."));
    if (!formAccountId) {
      setFormError("Сначала создайте счёт");
      return;
    }
    if (!formCategoryId) {
      setFormError("Выберите категорию");
      return;
    }
    if (!Number.isFinite(amount) || amount <= 0) {
      setFormError("Сумма должна быть больше нуля");
      return;
    }
    setSaving(true);
    try {
      const occurredAt = formOccurredAt.length === 16 ? `${formOccurredAt}:00` : formOccurredAt;
      const payload: api.TransactionPayload = {
        accountId: Number(formAccountId),
        categoryId: Number(formCategoryId),
        amount: amount.toFixed(2),
        occurredAt,
        comment: formComment.trim() || null,
      };
      if (editingId !== null) {
        await api.updateTransaction(editingId, payload);
        toast.success("Операция обновлена");
      } else {
        await api.createTransaction(payload);
        setFormAmount("");
        setFormComment("");
        setFormOccurredAt(nowLocalInput());
        toast.success("Операция добавлена");
      }
      setFormOpen(false);
      setEditingId(null);
      await loadTransactions();
    } catch (err) {
      setFormError(err instanceof ApiError ? err.message : "Не удалось сохранить операцию");
    } finally {
      setSaving(false);
    }
  };

  const handleDelete = async (id: number) => {
    if (!window.confirm("Удалить операцию?")) return;
    setDeletingId(id);
    setError(null);
    try {
      await api.deleteTransaction(id);
      toast.success("Операция удалена");
      await loadTransactions();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Не удалось удалить операцию");
    } finally {
      setDeletingId(null);
    }
  };

  const setFilter = (patch: Partial<Filters>) => setFilters((prev) => ({ ...prev, ...patch }));

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="space-y-1">
          <h1 className="m-0 text-2xl font-semibold tracking-tight">Операции</h1>
          <p className="m-0 text-sm text-muted-foreground">
            Доходы и расходы по счетам и категориям
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <Button
            type="button"
            variant="outline"
            disabled={loading}
            onClick={() => void loadTransactions()}
          >
            <RefreshCw className={cn(loading && "animate-spin")} />
            Обновить
          </Button>
          <Button
            type="button"
            disabled={refsLoaded && accounts.length === 0}
            onClick={openCreate}
          >
            <Plus />
            Добавить операцию
          </Button>
        </div>
      </div>

      {refsLoaded && accounts.length === 0 && (
        <div className="rounded-lg border border-dashed px-4 py-3 text-sm text-muted-foreground">
          Чтобы добавить операцию, сначала создайте счёт на странице{" "}
          <Link to="/accounting/accounts" className="font-medium underline underline-offset-4">
            Счета
          </Link>
          .
        </div>
      )}

      <Card>
        <CardContent className="space-y-4 p-5">
          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-6">
            <div className="space-y-1.5">
              <Label htmlFor="filter-date-from" className="text-xs font-normal text-muted-foreground">
                С даты
              </Label>
              <Input
                id="filter-date-from"
                type="date"
                value={filters.dateFrom}
                onChange={(e) => setFilter({ dateFrom: e.target.value })}
              />
            </div>
            <div className="space-y-1.5">
              <Label htmlFor="filter-date-to" className="text-xs font-normal text-muted-foreground">
                По дату
              </Label>
              <Input
                id="filter-date-to"
                type="date"
                value={filters.dateTo}
                onChange={(e) => setFilter({ dateTo: e.target.value })}
              />
            </div>
            <div className="space-y-1.5">
              <Label className="text-xs font-normal text-muted-foreground">Тип</Label>
              <Select
                value={filters.kind}
                onValueChange={(value) => setFilter({ kind: value as Kind | typeof ALL })}
              >
                <SelectTrigger aria-label="Тип">
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  <SelectItem value={ALL}>Все</SelectItem>
                  <SelectItem value="income">Доходы</SelectItem>
                  <SelectItem value="expense">Расходы</SelectItem>
                </SelectContent>
              </Select>
            </div>
            <div className="space-y-1.5">
              <Label className="text-xs font-normal text-muted-foreground">Категория</Label>
              <Select
                value={filters.categoryId}
                onValueChange={(value) => setFilter({ categoryId: value })}
              >
                <SelectTrigger aria-label="Категория">
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  <SelectItem value={ALL}>Все</SelectItem>
                  {categories.map((category) => (
                    <SelectItem key={category.id} value={String(category.id)}>
                      <span className="flex items-center gap-2">
                        <CategoryIcon
                          icon={category.icon}
                          color={category.color}
                          kind={category.kind}
                          size="sm"
                        />
                        {category.name}
                      </span>
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </div>
            <div className="space-y-1.5">
              <Label className="text-xs font-normal text-muted-foreground">Счёт</Label>
              <Select
                value={filters.accountId}
                onValueChange={(value) => setFilter({ accountId: value })}
              >
                <SelectTrigger aria-label="Счёт">
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  <SelectItem value={ALL}>Все</SelectItem>
                  {accounts.map((account) => (
                    <SelectItem key={account.id} value={String(account.id)}>
                      {account.name}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </div>
            <div className="space-y-1.5">
              <Label htmlFor="filter-q" className="text-xs font-normal text-muted-foreground">
                Поиск по комментарию
              </Label>
              <Input
                id="filter-q"
                placeholder="например, продукты"
                value={filters.q}
                onChange={(e) => setFilter({ q: e.target.value })}
              />
            </div>
          </div>
          {hasActiveFilters(filters) && (
            <Button
              type="button"
              variant="outline"
              size="sm"
              onClick={() => setFilters(EMPTY_FILTERS)}
            >
              Сбросить фильтры
            </Button>
          )}
        </CardContent>
      </Card>

      {error && (
        <div
          role="alert"
          className="rounded-lg border border-destructive/40 bg-destructive/10 px-4 py-3 text-sm text-destructive"
        >
          {error}
        </div>
      )}

      {data && (
        <div className="grid gap-4 sm:grid-cols-3">
          <StatCard
            label="Доходы за период"
            value={`+${formatMoney(data.sumIncome)} ₽`}
            hint="По текущим фильтрам"
            Icon={TrendingUp}
            tone="income"
          />
          <StatCard
            label="Расходы за период"
            value={`−${formatMoney(data.sumExpense)} ₽`}
            hint="По текущим фильтрам"
            Icon={TrendingDown}
            tone="expense"
          />
          <StatCard
            label="Итого"
            value={`${formatMoney(Number(data.sumIncome) - Number(data.sumExpense))} ₽`}
            hint="Доходы минус расходы"
            Icon={Scale}
          />
        </div>
      )}

      <Card>
        <CardContent className="p-0">
          {loading ? (
            <div className="space-y-2 p-5">
              {Array.from({ length: 6 }, (_, index) => (
                <Skeleton key={index} className="h-10 w-full" />
              ))}
            </div>
          ) : !data || data.items.length === 0 ? (
            <div className="m-5 flex h-[200px] items-center justify-center rounded-md border border-dashed text-sm text-muted-foreground">
              Операций нет.
            </div>
          ) : (
            <>
              <Table>
                <TableHeader>
                  <TableRow className="hover:bg-transparent">
                    <TableHead>Категория</TableHead>
                    <TableHead>Счёт</TableHead>
                    <TableHead>Дата</TableHead>
                    <TableHead className="text-right">Сумма</TableHead>
                    <TableHead className="w-24" />
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {data.items.map((transaction) => {
                    const category = categoryMap.get(transaction.categoryId);
                    const account = accountMap.get(transaction.accountId);
                    const isIncome = transaction.kind === "income";
                    return (
                      <TableRow
                        key={transaction.id}
                        className={deletingId === transaction.id ? "opacity-50" : undefined}
                      >
                        <TableCell className="whitespace-nowrap">
                          <div className="flex items-center gap-3">
                            <CategoryIcon
                              icon={category?.icon}
                              color={category?.color}
                              kind={transaction.kind}
                              size="sm"
                            />
                            <div className="min-w-0">
                              <div className="flex items-center gap-1.5 font-medium">
                                <span>{category?.name ?? `#${transaction.categoryId}`}</span>
                                {transaction.source === "interest" && (
                                  <Badge
                                    variant="secondary"
                                    className="bg-income/10 text-income"
                                    title="Начисление процентов по накопительному счёту"
                                  >
                                    %
                                  </Badge>
                                )}
                              </div>
                              {transaction.comment && (
                                <div className="text-xs text-muted-foreground">
                                  {transaction.comment}
                                </div>
                              )}
                            </div>
                          </div>
                        </TableCell>
                        <TableCell className="text-muted-foreground">
                          {account?.name ?? `#${transaction.accountId}`}
                        </TableCell>
                        <TableCell className="whitespace-nowrap text-muted-foreground">
                          {formatOccurredAt(transaction.occurredAt)}
                        </TableCell>
                        <TableCell
                          className={cn(
                            "whitespace-nowrap text-right font-medium tabular-nums",
                            isIncome ? "text-income" : "text-expense",
                          )}
                        >
                          {isIncome ? "+" : "−"}
                          {formatMoney(transaction.amount)} ₽
                        </TableCell>
                        <TableCell className="w-24 text-right">
                          <div className="flex items-center justify-end gap-1">
                            <Button
                              type="button"
                              variant="ghost"
                              size="icon"
                              className="text-muted-foreground"
                              title="Редактировать операцию"
                              aria-label="Редактировать операцию"
                              onClick={() => openEdit(transaction)}
                            >
                              <Pencil />
                            </Button>
                            <Button
                              type="button"
                              variant="ghost"
                              size="icon"
                              className="text-muted-foreground hover:text-destructive"
                              title="Удалить операцию"
                              aria-label="Удалить операцию"
                              disabled={deletingId === transaction.id}
                              onClick={() => void handleDelete(transaction.id)}
                            >
                              <Trash2 />
                            </Button>
                          </div>
                        </TableCell>
                      </TableRow>
                    );
                  })}
                </TableBody>
              </Table>
              <div className="flex items-center justify-between gap-3 border-t px-4 py-3">
                <span className="text-sm text-muted-foreground">
                  Показано {data.items.length} из {data.total}
                </span>
                {data.items.length < data.total && (
                  <Button
                    type="button"
                    variant="outline"
                    size="sm"
                    disabled={loadingMore}
                    onClick={() => void handleLoadMore()}
                  >
                    {loadingMore ? "Загружаем…" : "Показать ещё"}
                  </Button>
                )}
              </div>
            </>
          )}
        </CardContent>
      </Card>

      <Dialog open={formOpen} onOpenChange={handleFormOpenChange}>
        <DialogContent className="sm:max-w-md">
          <DialogHeader>
            <DialogTitle>{editingId !== null ? "Редактировать операцию" : "Новая операция"}</DialogTitle>
            <DialogDescription>Доход или расход по счёту и категории</DialogDescription>
          </DialogHeader>
          <form onSubmit={handleSubmit} className="space-y-4">
            <Tabs value={formKind} onValueChange={(value) => setFormKind(value as Kind)}>
              <TabsList className="grid w-full grid-cols-2">
                <TabsTrigger value="expense">Расход</TabsTrigger>
                <TabsTrigger value="income">Доход</TabsTrigger>
              </TabsList>
            </Tabs>

            <div className="space-y-1.5">
              <Label htmlFor="tx-category">Категория</Label>
              <Select
                value={formCategoryId}
                onValueChange={setFormCategoryId}
                disabled={formCategories.length === 0}
              >
                <SelectTrigger id="tx-category">
                  <SelectValue placeholder="Выберите категорию" />
                </SelectTrigger>
                <SelectContent>
                  {formCategories.map((category) => (
                    <SelectItem key={category.id} value={String(category.id)}>
                      <span className="flex items-center gap-2">
                        <CategoryIcon
                          icon={category.icon}
                          color={category.color}
                          kind={category.kind}
                          size="sm"
                        />
                        {category.name}
                      </span>
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </div>

            <div className="grid gap-4 sm:grid-cols-2">
              <div className="space-y-1.5">
                <Label htmlFor="tx-account">Счёт</Label>
                <Select
                  value={formAccountId}
                  onValueChange={setFormAccountId}
                  disabled={accounts.length === 0}
                >
                  <SelectTrigger id="tx-account">
                    <SelectValue placeholder="Нет счетов" />
                  </SelectTrigger>
                  <SelectContent>
                    {accounts.map((account) => (
                      <SelectItem key={account.id} value={String(account.id)}>
                        {account.name}
                      </SelectItem>
                    ))}
                  </SelectContent>
                </Select>
              </div>
              <div className="space-y-1.5">
                <Label htmlFor="tx-amount">Сумма, ₽</Label>
                <Input
                  id="tx-amount"
                  required
                  type="number"
                  step="0.01"
                  min="0.01"
                  placeholder="0.00"
                  value={formAmount}
                  onChange={(e) => setFormAmount(e.target.value)}
                />
              </div>
            </div>

            <div className="space-y-1.5">
              <Label htmlFor="tx-occurred">Дата и время</Label>
              <Input
                id="tx-occurred"
                required
                type="datetime-local"
                value={formOccurredAt}
                onChange={(e) => setFormOccurredAt(e.target.value)}
              />
            </div>

            <div className="space-y-1.5">
              <Label htmlFor="tx-comment">Комментарий</Label>
              <Input
                id="tx-comment"
                maxLength={500}
                placeholder="Необязательно"
                value={formComment}
                onChange={(e) => setFormComment(e.target.value)}
              />
            </div>

            {formError && (
              <p role="alert" className="m-0 text-sm text-destructive">
                {formError}
              </p>
            )}

            <DialogFooter>
              <Button type="button" variant="outline" onClick={() => handleFormOpenChange(false)}>
                Отмена
              </Button>
              <Button type="submit" disabled={saving || accounts.length === 0}>
                {saving
                  ? "Сохраняем…"
                  : editingId !== null
                    ? "Сохранить"
                    : "Добавить"}
              </Button>
            </DialogFooter>
          </form>
        </DialogContent>
      </Dialog>
    </div>
  );
}
