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
import type {
  Category,
  Transaction,
  TransactionKind,
  TransactionList,
} from "../../api/accounting";
import { ApiError } from "../../api/client";
import { CategoryIcon } from "../../components/CategoryIcon";
import { CategoryTreeSelect } from "../../components/CategoryTreeSelect";
import { LockedActionButton } from "../../components/LockedActionButton";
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
  kind: TransactionKind | typeof ALL;
  categoryId: string; // ALL | String(id)
  accountId: string; // ALL | String(id)
  q: string;
}

/** Операции сплита, кредита и бонусов правятся только в своих разделах на странице счёта. */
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

/** Причины блокировки сплит-операций — показываем в тосте по клику на иконку. */
const SPLIT_EDIT_LOCKED =
  "Операция связана со сплитом — правка изменит график платежей. Меняйте её в разделе «Покупки в сплит» на странице сплит-счёта (досрочное погашение / удаление покупки).";
const SPLIT_DELETE_LOCKED =
  "Операция связана со сплитом — удаление изменит график платежей. Удалить покупку можно в разделе «Покупки в сплит» на странице сплит-счёта.";

/** Причины блокировки операций кредита. */
const CREDIT_EDIT_LOCKED =
  "Операция создана кредитом — правка изменит график платежей. Платежи по кредиту проводятся в разделе «Кредит» на странице счёта (оплата / досрочное погашение).";
const CREDIT_DELETE_LOCKED =
  "Операция создана кредитом — удаление изменит график платежей. Платежи по кредиту проводятся в разделе «Кредит» на странице счёта.";

/** Причины блокировки операций бонусной программы. */
const BONUS_EDIT_LOCKED =
  "Операция бонусной программы — правка изменит баланс баллов. Списание баллов и вывод кэшбэка делаются в блоке «Кэшбэк» на странице карты.";
const BONUS_DELETE_LOCKED =
  "Операция бонусной программы — удаление изменит баланс баллов. Списание баллов и вывод кэшбэка делаются в блоке «Кэшбэк» на странице карты.";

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
  const [formKind, setFormKind] = useState<TransactionKind>("expense");
  const [formCategoryId, setFormCategoryId] = useState("");
  const [formAccountId, setFormAccountId] = useState("");
  const [formToAccountId, setFormToAccountId] = useState("");
  const [formAmount, setFormAmount] = useState("");
  const [formOccurredAt, setFormOccurredAt] = useState(() => nowLocalInput());
  const [formComment, setFormComment] = useState("");
  const [formMcc, setFormMcc] = useState("");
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
    () =>
      formKind === "transfer" ? [] : categories.filter((c) => c.kind === formKind && !c.isArchived),
    [categories, formKind],
  );

  /**
   * Выбранная карта с включённым авто-пополнением (для подсказки в форме):
   * при нехватке средств недостающее переведётся с её счёта-источника.
   */
  const formFundingCard = useMemo(() => {
    if (formKind === "income") return undefined;
    const selected = accounts.find((account) => String(account.id) === formAccountId);
    if (!selected || selected.type !== "card" || !selected.fundingEnabled) return undefined;
    return selected;
  }, [accounts, formAccountId, formKind]);
  const formFundingSourceName = formFundingCard?.fundingAccountId
    ? (accounts.find((account) => account.id === formFundingCard.fundingAccountId)?.name ??
      `#${formFundingCard.fundingAccountId}`)
    : null;

  // Переводы бывают только между обычными счетами (сплит и кредит — через свои разделы)
  const transferAccounts = useMemo(
    () => accounts.filter((account) => account.type !== "split" && account.type !== "credit"),
    [accounts],
  );
  const transferAccountIds = useMemo(
    () => transferAccounts.map((account) => String(account.id)),
    [transferAccounts],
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

  // Для перевода счета должны быть разными и не сплит-счетами
  useEffect(() => {
    if (formKind !== "transfer" || transferAccountIds.length === 0) return;
    const from = transferAccountIds.includes(formAccountId)
      ? formAccountId
      : transferAccountIds[0];
    const to =
      transferAccountIds.includes(formToAccountId) && formToAccountId !== from
        ? formToAccountId
        : (transferAccountIds.find((id) => id !== from) ?? "");
    if (from !== formAccountId) setFormAccountId(from);
    if (to !== formToAccountId) setFormToAccountId(to);
  }, [formKind, transferAccountIds, formAccountId, formToAccountId]);

  const transferAccountsReady = transferAccountIds.length >= 2;

  // Счета, выбранные в форме перевода: нужны для подсказок про льготный период карты
  const formFromAccount = accountMap.get(Number(formAccountId));
  const formToAccount = accountMap.get(Number(formToAccountId));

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

  /** Переключение вида операции: категория обязательна только для дохода/расхода. */
  const handleFormKindChange = (next: TransactionKind) => {
    setFormKind(next);
    // Сбрасываем прошлую ошибку (например «Выберите категорию»), чтобы она не висела на другом табе
    setFormError(null);
    // У перевода категории нет — очищаем выбор; при возврате к доходу/расходу
    // категорию подставит эффект выше
    if (next === "transfer") setFormCategoryId("");
  };

  const openCreate = () => {
    setEditingId(null);
    setFormError(null);
    setFormKind("expense");
    setFormCategoryId("");
    setFormToAccountId("");
    setFormAmount("");
    setFormComment("");
    setFormMcc("");
    setFormOccurredAt(nowLocalInput());
    setFormOpen(true);
  };

  /** Редактирование любой операции, включая начисления процентов (source=interest). */
  const openEdit = (transaction: Transaction) => {
    setEditingId(transaction.id);
    setFormError(null);
    setFormKind(transaction.kind);
    // У перевода categoryId === null — не превращаем его в строку "null"
    setFormCategoryId(transaction.categoryId != null ? String(transaction.categoryId) : "");
    setFormAccountId(String(transaction.accountId));
    setFormToAccountId(transaction.toAccountId != null ? String(transaction.toAccountId) : "");
    setFormAmount(String(transaction.amount));
    // «2026-01-25T00:00:00» → «2026-01-25T00:00» (формат datetime-local)
    setFormOccurredAt(transaction.occurredAt.slice(0, 16));
    setFormComment(transaction.comment ?? "");
    setFormMcc(transaction.mcc ?? "");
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
    const isTransfer = formKind === "transfer";
    // Категория обязательна только для дохода/расхода: у перевода её нет (category_id NULL)
    if (!isTransfer && !formCategoryId) {
      setFormError("Выберите категорию");
      return;
    }
    if (!Number.isFinite(amount) || amount <= 0) {
      setFormError("Сумма должна быть больше нуля");
      return;
    }
    if (isTransfer) {
      if (!formToAccountId) {
        setFormError("Выберите счёт-получатель");
        return;
      }
      if (formToAccountId === formAccountId) {
        setFormError("Счёт-источник и счёт-получатель должны различаться");
        return;
      }
    }
    const mcc = isTransfer ? "" : formMcc.trim();
    if (mcc !== "" && !/^\d{4}$/.test(mcc)) {
      setFormError("MCC — ровно 4 цифры (или оставьте поле пустым)");
      return;
    }
    setSaving(true);
    try {
      const occurredAt = formOccurredAt.length === 16 ? `${formOccurredAt}:00` : formOccurredAt;
      const comment = formComment.trim() || null;
      const money = amount.toFixed(2);
      if (isTransfer) {
        // Перевод: POST /accounting/transfers — категория не передаётся (на бэке всегда NULL)
        const fromAccountId = Number(formAccountId);
        const toAccountId = Number(formToAccountId);
        if (editingId !== null) {
          await api.updateTransaction(editingId, {
            accountId: fromAccountId,
            toAccountId,
            amount: money,
            occurredAt,
            comment,
          });
          toast.success("Операция обновлена");
        } else {
          await api.createTransfer({
            fromAccountId,
            toAccountId,
            amount: money,
            occurredAt,
            comment,
          });
          setFormAmount("");
          setFormComment("");
          setFormOccurredAt(nowLocalInput());
          toast.success("Перевод выполнен");
        }
      } else {
        const payload: api.TransactionPayload = {
          accountId: Number(formAccountId),
          categoryId: Number(formCategoryId),
          amount: money,
          occurredAt,
          comment,
          mcc: mcc === "" ? null : mcc,
        };
        if (editingId !== null) {
          await api.updateTransaction(editingId, payload);
          toast.success("Операция обновлена");
        } else {
          await api.createTransaction(payload);
          setFormAmount("");
          setFormComment("");
          setFormMcc("");
          setFormOccurredAt(nowLocalInput());
          toast.success("Операция добавлена");
        }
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
                onValueChange={(value) => setFilter({ kind: value as TransactionKind | typeof ALL })}
              >
                <SelectTrigger aria-label="Тип">
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  <SelectItem value={ALL}>Все</SelectItem>
                  <SelectItem value="income">Доходы</SelectItem>
                  <SelectItem value="expense">Расходы</SelectItem>
                  <SelectItem value="transfer">Переводы</SelectItem>
                </SelectContent>
              </Select>
            </div>
            <div className="space-y-1.5">
              <Label className="text-xs font-normal text-muted-foreground">Категория</Label>
              <CategoryTreeSelect
                categories={categories}
                value={filters.categoryId === ALL ? null : Number(filters.categoryId)}
                onChange={(categoryId) =>
                  setFilter({ categoryId: categoryId != null ? String(categoryId) : ALL })
                }
                allowClear
                clearLabel="Все"
                placeholder="Все"
                ariaLabel="Категория"
              />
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

      {data && Number(data.sumTransfer) > 0 && (
        <p className="m-0 text-sm text-muted-foreground">
          Переводы между счетами за период: {formatMoney(data.sumTransfer)} ₽ — в доходы и расходы не
          входят.
        </p>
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
                    const category =
                      transaction.categoryId !== null
                        ? categoryMap.get(transaction.categoryId)
                        : undefined;
                    const account = accountMap.get(transaction.accountId);
                    const isTransfer = transaction.kind === "transfer";
                    const isIncome = transaction.kind === "income";
                    const locked = isLockedTransaction(transaction);
                    const creditLocked = isCreditSource(transaction);
                    const bonusLocked = isBonusSource(transaction);
                    const transferTo =
                      transaction.toAccountId !== null
                        ? accountMap.get(transaction.toAccountId)
                        : undefined;
                    return (
                      <TableRow
                        key={transaction.id}
                        className={deletingId === transaction.id ? "opacity-50" : undefined}
                      >
                        <TableCell className="whitespace-nowrap">
                          <div className="flex items-center gap-3">
                            <CategoryIcon
                              icon={isTransfer ? "arrow-left-right" : category?.icon}
                              color={category?.color}
                              kind={transaction.kind}
                              size="sm"
                            />
                            <div className="min-w-0">
                              <div className="flex items-center gap-1.5 font-medium">
                                <span>
                                  {isTransfer
                                    ? "Перевод"
                                    : (category?.name ?? `#${transaction.categoryId}`)}
                                </span>
                                {transaction.source === "interest" && (
                                  <Badge
                                    variant="secondary"
                                    className="bg-income/10 text-income"
                                    title="Начисление процентов по накопительному счёту"
                                  >
                                    %
                                  </Badge>
                                )}
                                {transaction.source === "auto_topup" && (
                                  <Badge
                                    variant="secondary"
                                    className="bg-primary/10 text-primary"
                                    title="Авто-пополнение карты с накопительного счёта"
                                  >
                                    Авто-пополнение
                                  </Badge>
                                )}
                                {locked && (
                                  <Badge
                                    variant="secondary"
                                    title={
                                      creditLocked
                                        ? "Операция создана кредитом — правьте её на странице счёта-кредита"
                                        : bonusLocked
                                          ? "Операция бонусной программы — правьте её в блоке «Кэшбэк»"
                                          : "Операция создана сплитом — правьте её на странице сплит-счёта"
                                    }
                                  >
                                    {creditLocked ? "Кредит" : bonusLocked ? "Кэшбэк" : "Сплит"}
                                  </Badge>
                                )}
                              </div>
                              {transaction.comment && (
                                <div className="text-xs text-muted-foreground">
                                  {transaction.comment}
                                </div>
                              )}
                              {transaction.mcc && (
                                <div className="text-xs text-muted-foreground">
                                  MCC {transaction.mcc}
                                </div>
                              )}
                            </div>
                          </div>
                        </TableCell>
                        <TableCell className="text-muted-foreground">
                          {isTransfer
                            ? `${account?.name ?? `#${transaction.accountId}`} → ${
                                transferTo?.name ?? `#${transaction.toAccountId}`
                              }`
                            : (account?.name ?? `#${transaction.accountId}`)}
                        </TableCell>
                        <TableCell className="whitespace-nowrap text-muted-foreground">
                          {formatOccurredAt(transaction.occurredAt)}
                        </TableCell>
                        <TableCell
                          className={cn(
                            "whitespace-nowrap text-right font-medium tabular-nums",
                            isTransfer
                              ? "text-muted-foreground"
                              : isIncome
                                ? "text-income"
                                : "text-expense",
                          )}
                        >
                          {isTransfer ? "" : isIncome ? "+" : "−"}
                          {formatMoney(transaction.amount)} ₽
                        </TableCell>
                        <TableCell className="w-24 text-right">
                          <div className="flex items-center justify-end gap-1">
                            <LockedActionButton
                              variant="ghost"
                              size="icon"
                              className="text-muted-foreground"
                              lockedHint={
                                locked
                                  ? creditLocked
                                    ? CREDIT_EDIT_LOCKED
                                    : bonusLocked
                                      ? BONUS_EDIT_LOCKED
                                      : SPLIT_EDIT_LOCKED
                                  : null
                              }
                              actionTitle="Редактировать операцию"
                              aria-label="Редактировать операцию"
                              onAction={() => openEdit(transaction)}
                            >
                              <Pencil />
                            </LockedActionButton>
                            <LockedActionButton
                              variant="ghost"
                              size="icon"
                              className="text-muted-foreground hover:text-destructive"
                              lockedHint={
                                locked
                                  ? creditLocked
                                    ? CREDIT_DELETE_LOCKED
                                    : bonusLocked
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
            <DialogDescription>
              {formKind === "transfer"
                ? "Перевод между своими счетами"
                : "Доход или расход по счёту и категории"}
            </DialogDescription>
          </DialogHeader>
          <form onSubmit={handleSubmit} className="space-y-4">
            <Tabs
              value={formKind}
              onValueChange={(value) => handleFormKindChange(value as TransactionKind)}
            >
              <TabsList className="grid w-full grid-cols-3">
                <TabsTrigger value="expense">Расход</TabsTrigger>
                <TabsTrigger value="income">Доход</TabsTrigger>
                <TabsTrigger
                  value="transfer"
                  disabled={!transferAccountsReady}
                  title={
                    transferAccountsReady
                      ? undefined
                      : "Для перевода нужно минимум два счёта (сплит и кредит не участвуют)"
                  }
                >
                  Перевод
                </TabsTrigger>
              </TabsList>
            </Tabs>

            {formKind !== "transfer" && (
            <div className="space-y-1.5">
              <Label htmlFor="tx-category">Категория</Label>
              <CategoryTreeSelect
                id="tx-category"
                categories={formCategories}
                kind={formKind}
                value={formCategoryId ? Number(formCategoryId) : null}
                onChange={(categoryId) =>
                  setFormCategoryId(categoryId != null ? String(categoryId) : "")
                }
                disabled={formCategories.length === 0}
                placeholder="Выберите категорию"
              />
            </div>
            )}

            <div className="grid gap-4 sm:grid-cols-2">
              <div className="space-y-1.5">
                <Label htmlFor="tx-account">
                  {formKind === "transfer" ? "Счёт-источник" : "Счёт"}
                </Label>
                <Select
                  value={formAccountId}
                  onValueChange={setFormAccountId}
                  disabled={accounts.length === 0}
                >
                  <SelectTrigger id="tx-account">
                    <SelectValue placeholder="Нет счетов" />
                  </SelectTrigger>
                  <SelectContent>
                    {(formKind === "transfer" ? transferAccounts : accounts).map((account) => (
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

            {formFundingCard && formFundingSourceName && (
              <p className="m-0 rounded-lg border bg-muted/30 px-3 py-2 text-xs text-muted-foreground">
                Авто-пополнение: при нехватке средств на карте «{formFundingCard.name}»
                недостающее переведётся со счёта «{formFundingSourceName}»
              </p>
            )}

            {formKind === "transfer" && (
              <div className="space-y-1.5">
                <Label htmlFor="tx-to-account">Счёт-получатель</Label>
                <Select
                  value={formToAccountId}
                  onValueChange={setFormToAccountId}
                  disabled={transferAccounts.length < 2}
                >
                  <SelectTrigger id="tx-to-account">
                    <SelectValue placeholder="Выберите счёт" />
                  </SelectTrigger>
                  <SelectContent>
                    {transferAccounts
                      .filter((account) => String(account.id) !== formAccountId)
                      .map((account) => (
                        <SelectItem key={account.id} value={String(account.id)}>
                          {account.name}
                        </SelectItem>
                      ))}
                  </SelectContent>
                </Select>
                <p className="text-xs text-muted-foreground">
                  Переводы между своими счетами: в доходы и расходы не попадают. Платежи
                  по сплиту оформляются в блоке сплит-счёта, платежи по кредиту — в разделе
                  «Кредит» на странице счёта-кредита.
                </p>
                {(formFromAccount?.type === "credit_card" ||
                  formToAccount?.type === "credit_card") && (
                  <div className="space-y-1 rounded-lg border bg-muted/30 p-3 text-xs text-muted-foreground">
                    {formFromAccount?.type === "credit_card" && (
                      <p className="m-0">
                        Перевод с кредитной карты «{formFromAccount.name}» — трата в льготный
                        период: долг растёт, сумма входит в лимит переводов за расчётный месяц
                        (8–7).
                        {formFromAccount.transferLimit !== null && (
                          <>
                            {" "}
                            Осталось{" "}
                            <span className="font-medium tabular-nums text-foreground">
                              {formatMoney(formFromAccount.transferLimitRemaining ?? "0")} ₽
                            </span>{" "}
                            из {formatMoney(formFromAccount.transferLimit)} ₽.
                          </>
                        )}
                      </p>
                    )}
                    {formToAccount?.type === "credit_card" && (
                      <p className="m-0">
                        Перевод на кредитную карту «{formToAccount.name}» — погашение долга:
                        долг уменьшается, доступный лимит растёт.
                      </p>
                    )}
                  </div>
                )}
              </div>
            )}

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

            {formKind !== "transfer" && (
              <div className="space-y-1.5">
                <Label htmlFor="tx-mcc">MCC</Label>
                <Input
                  id="tx-mcc"
                  inputMode="numeric"
                  maxLength={4}
                  placeholder="Необязательно · 4 цифры"
                  value={formMcc}
                  onChange={(e) => setFormMcc(e.target.value)}
                />
                <p className="m-0 text-xs text-muted-foreground">
                  Код категории покупки из выписки банка — по нему определяется категория
                  кэшбэка.
                </p>
              </div>
            )}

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
