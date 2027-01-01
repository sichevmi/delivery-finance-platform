import {
  ArrowDownLeft,
  ArrowLeft,
  ArrowUpRight,
  CreditCard,
  Landmark,
  Pencil,
  Percent,
  Split,
  Trash2,
  Wallet,
} from "lucide-react";
import type { LucideIcon } from "lucide-react";
import { useCallback, useEffect, useMemo, useState } from "react";
import type { FormEvent } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { toast } from "sonner";
import * as api from "../../api/accounting";
import type {
  Account,
  AccountType,
  Category,
  Transaction,
  TransactionList,
} from "../../api/accounting";
import { ApiError } from "../../api/client";
import { CategoryIcon } from "../../components/CategoryIcon";
import { CategoryTreeSelect } from "../../components/CategoryTreeSelect";
import {
  EMPTY_INTEREST_VALUES,
  InterestFields,
  activeRateInfo,
  dailyForecast,
  interestPayload,
  interestValuesFromAccount,
} from "../../components/InterestFields";
import type { InterestFormValues } from "../../components/InterestFields";
import { LockedActionButton } from "../../components/LockedActionButton";
import { SplitAccountPanel } from "../../components/SplitAccountPanel";
import {
  EMPTY_SPLIT_VALUES,
  SplitFields,
  splitPayload,
  splitValuesFromAccount,
} from "../../components/SplitFields";
import type { SplitFormValues } from "../../components/SplitFields";
import { CreditCardPanel } from "../../components/CreditCardPanel";
import { BonusPanel } from "../../components/BonusPanel";
import {
  CreditCardFields,
  EMPTY_CREDIT_CARD_VALUES,
  creditCardPayload,
  creditCardValuesFromAccount,
} from "../../components/CreditCardFields";
import type { CreditCardFormValues } from "../../components/CreditCardFields";
import { CreditPanel } from "../../components/CreditPanel";
import {
  CreditFields,
  EMPTY_CREDIT_VALUES,
  creditPayload,
  creditValuesError,
  creditValuesFromAccount,
} from "../../components/CreditFields";
import type { CreditFormValues } from "../../components/CreditFields";
import {
  EMPTY_FUNDING_VALUES,
  fundingPayload,
  FundingFields,
  fundingValuesFromAccount,
} from "../../components/FundingFields";
import type { FundingFormValues } from "../../components/FundingFields";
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
import { Progress } from "@/components/ui/progress";
import { Skeleton } from "@/components/ui/skeleton";
import { Switch } from "@/components/ui/switch";
import { cn } from "@/lib/utils";
import { formatDayMonth, formatMoney } from "../../utils/format";
import { ACCOUNT_TYPES, accountTypeMeta } from "./AccountsPage";

const PAGE_SIZE = 50;

/** Операции сплита правятся и удаляются только через блок сплита — объясняем это в тосте. */
const SPLIT_EDIT_LOCKED =
  "Операция связана со сплитом — правка изменит график платежей. Меняйте её в разделе «Покупки в сплит» (досрочное погашение / удаление покупки).";
const SPLIT_DELETE_LOCKED =
  "Операция связана со сплитом — удаление изменит график платежей. Удалить покупку можно в разделе «Покупки в сплит».";

/** Операции кредита правятся и удаляются только через раздел «Кредит». */
const CREDIT_EDIT_LOCKED =
  "Операция создана кредитом — правка изменит график платежей. Меняйте её в разделе «Кредит» (оплата / досрочное погашение).";
const CREDIT_DELETE_LOCKED =
  "Операция создана кредитом — удаление изменит график платежей. Отменить платёж по кредиту нельзя — используйте досрочное погашение.";

/** Перевод нельзя править со страницы счёта. */
const TRANSFER_EDIT_LOCKED = "Переводы редактируются в разделе «Операции»";

/** Операции бонусной программы правятся и удаляются только через раздел «Кэшбэк». */
const BONUS_EDIT_LOCKED =
  "Операция бонусной программы — правка изменит баланс баллов. Списание баллов и вывод кэшбэка делаются в блоке «Кэшбэк».";
const BONUS_DELETE_LOCKED =
  "Операция бонусной программы — удаление изменит баланс баллов. Списание баллов и вывод кэшбэка делаются в блоке «Кэшбэк».";

/** Операция создана сплитом, кредитом или бонусной программой — правится в своём разделе. */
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

/** «2026-12-25T14:30:00» → «25 декабря, 14:30». */
function formatOccurredAt(iso: string): string {
  const [datePart, timePart] = iso.split("T");
  const day = formatDayMonth(datePart);
  const time = timePart ? timePart.slice(0, 5) : "";
  return time ? `${day}, ${time}` : day;
}

interface TileProps {
  label: string;
  value: string;
  Icon: LucideIcon;
  tone?: "income" | "expense";
}

function Tile({ label, value, Icon, tone }: TileProps) {
  return (
    <Card>
      <CardContent className="flex items-start justify-between gap-3 p-4">
        <div className="min-w-0 space-y-1">
          <div className="text-xs text-muted-foreground">{label}</div>
          <div
            className={cn(
              "truncate text-lg font-semibold tabular-nums tracking-tight",
              tone === "income" && "text-income",
              tone === "expense" && "text-expense",
            )}
          >
            {value} ₽
          </div>
        </div>
        <span
          className={cn(
            "flex h-9 w-9 shrink-0 items-center justify-center rounded-md bg-muted text-muted-foreground",
            tone === "income" && "bg-income/10 text-income",
            tone === "expense" && "bg-expense/10 text-expense",
          )}
          aria-hidden="true"
        >
          <Icon size={18} />
        </span>
      </CardContent>
    </Card>
  );
}

export default function AccountDetailPage() {
  const { id } = useParams<{ id: string }>();
  const accountId = Number(id);
  const navigate = useNavigate();

  const [account, setAccount] = useState<Account | null>(null);
  const [notFound, setNotFound] = useState(false);
  const [categories, setCategories] = useState<Map<number, Category>>(new Map());
  const [accounts, setAccounts] = useState<Account[]>([]);
  const [data, setData] = useState<TransactionList | null>(null);
  const [interestHistory, setInterestHistory] = useState<Transaction[]>([]);
  const [loading, setLoading] = useState(true);
  const [loadingMore, setLoadingMore] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [busyId, setBusyId] = useState<number | null>(null);

  const [dialogOpen, setDialogOpen] = useState(false);
  const [formName, setFormName] = useState("");
  const [formType, setFormType] = useState<AccountType>("cash");
  const [formInitial, setFormInitial] = useState("0");
  const [formArchived, setFormArchived] = useState(false);
  const [formInterest, setFormInterest] = useState<InterestFormValues>(EMPTY_INTEREST_VALUES);
  const [formSplit, setFormSplit] = useState<SplitFormValues>(EMPTY_SPLIT_VALUES);
  const [formCreditCard, setFormCreditCard] = useState<CreditCardFormValues>(
    EMPTY_CREDIT_CARD_VALUES,
  );
  const [formCredit, setFormCredit] = useState<CreditFormValues>(EMPTY_CREDIT_VALUES);
  const [formFunding, setFormFunding] = useState<FundingFormValues>(EMPTY_FUNDING_VALUES);
  const [formError, setFormError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);

  // Редактирование операции (включая начисления процентов: source=interest).
  const [txDialogOpen, setTxDialogOpen] = useState(false);
  const [editingTxId, setEditingTxId] = useState<number | null>(null);
  const [txCategoryId, setTxCategoryId] = useState("");
  const [txAmount, setTxAmount] = useState("");
  const [txOccurredAt, setTxOccurredAt] = useState("");
  const [txComment, setTxComment] = useState("");
  const [txMcc, setTxMcc] = useState("");
  const [txError, setTxError] = useState<string | null>(null);
  const [txSaving, setTxSaving] = useState(false);

  const load = useCallback(async () => {
    if (!Number.isFinite(accountId) || accountId <= 0) {
      setNotFound(true);
      setLoading(false);
      return;
    }
    setLoading(true);
    setError(null);
    try {
      const [accountList, cats, txs, interestTxs] = await Promise.all([
        api.getAccounts(true),
        api.getCategories(undefined, true),
        api.getTransactions({ accountId, limit: PAGE_SIZE, offset: 0 }),
        api.getTransactions({ accountId, source: "interest", limit: PAGE_SIZE, offset: 0 }),
      ]);
      const found = accountList.find((item) => item.id === accountId) ?? null;
      setAccount(found);
      setAccounts(accountList);
      setNotFound(found == null);
      setCategories(new Map(cats.map((category) => [category.id, category])));
      setData(txs);
      setInterestHistory(interestTxs.items);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Не удалось загрузить счёт");
    } finally {
      setLoading(false);
    }
  }, [accountId]);

  useEffect(() => {
    void load();
  }, [load]);

  const loadMore = async () => {
    if (!data) return;
    setLoadingMore(true);
    setError(null);
    try {
      const next = await api.getTransactions({
        accountId,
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

  const typeMeta = useMemo(() => accountTypeMeta(account?.type ?? "cash"), [account]);
  const TypeIcon = typeMeta.Icon;

  // --- блок «Проценты» (только type="savings") ---
  const isSavings = account?.type === "savings";
  const interestActive = useMemo(
    () => (isSavings && account ? activeRateInfo(account) : null),
    [isSavings, account],
  );
  const conditionAccount = useMemo(
    () => accounts.find((item) => item.id === account?.conditionAccountId) ?? null,
    [accounts, account],
  );
  const interestTotal = useMemo(
    () => interestHistory.reduce((sum, item) => sum + Number(item.amount), 0),
    [interestHistory],
  );
  /** Счета, доступные как счёт-условие: активные, кроме самого счёта. */
  const conditionCandidates = useMemo(
    () => accounts.filter((item) => !item.isArchived && item.id !== account?.id),
    [accounts, account],
  );
  const rateText = (value: string | null): string =>
    value === null ? "—" : `${Number(value)}% годовых`;
  const categoryList = useMemo(
    () => Array.from(categories.values()).filter((item) => !item.isArchived),
    [categories],
  );

  // --- блок «Сплит» (только type="split") ---
  const isSplit = account?.type === "split";
  /** Счета-источники платежей: активные, не сплит и не кредит, кроме самого счёта. */
  const paymentCandidates = useMemo(
    () =>
      accounts.filter(
        (item) =>
          !item.isArchived &&
          item.type !== "split" &&
          item.type !== "credit" &&
          item.id !== account?.id,
      ),
    [accounts, account],
  );

  // --- блок «Кредитная карта» (только type="credit_card") ---
  const isCreditCard = account?.type === "credit_card";
  /** Счета-источники погашений: активные, не сплит, не кредитные карты и не кредит, кроме самого счёта. */
  const creditCardPaymentCandidates = useMemo(
    () =>
      accounts.filter(
        (item) =>
          !item.isArchived &&
          item.type !== "split" &&
          item.type !== "credit_card" &&
          item.type !== "credit" &&
          item.id !== account?.id,
      ),
    [accounts, account],
  );

  // --- блок «Кредит» (только type="credit") ---
  const isCredit = account?.type === "credit";
  /** У кредита и кредитной карты нет начального остатка — поле в форме скрываем. */
  const noInitialBalance = formType === "credit" || formType === "credit_card";
  /** Счета-источники платежей по кредиту: активные, не сплит, не кредитка, не кредит. */
  const creditPaymentCandidates = useMemo(
    () =>
      accounts.filter(
        (item) =>
          !item.isArchived &&
          item.type !== "split" &&
          item.type !== "credit_card" &&
          item.type !== "credit" &&
          item.id !== account?.id,
      ),
    [accounts, account],
  );
  const expenseCategories = useMemo(
    () => categoryList.filter((item) => item.kind === "expense"),
    [categoryList],
  );
  const accountMap = useMemo(
    () => new Map(accounts.map((item) => [item.id, item])),
    [accounts],
  );
  /** Счета-источники авто-пополнения карты: активные накопительные, кроме самого счёта. */
  const fundingCandidates = useMemo(
    () =>
      accounts.filter(
        (item) => !item.isArchived && item.type === "savings" && item.id !== account?.id,
      ),
    [accounts, account],
  );
  /** Счёт-источник авто-пополнения текущей карты (для бейджа). */
  const fundingSource =
    account?.fundingAccountId != null ? accountMap.get(account.fundingAccountId) : undefined;
  /** Прогноз в день/месяц по ставке (ставка в % годовых). */
  const forecast = (rate: string | null) => {
    if (!rate || !account) return null;
    const perDay = dailyForecast(account.balance, rate);
    return { perDay, perMonth: Math.round(perDay * 30 * 100) / 100 };
  };

  const openEdit = () => {
    if (!account) return;
    setFormName(account.name);
    setFormType(account.type);
    setFormInitial(account.initialBalance);
    setFormArchived(account.isArchived);
    setFormInterest(interestValuesFromAccount(account));
    setFormSplit(splitValuesFromAccount(account));
    setFormCreditCard(creditCardValuesFromAccount(account));
    setFormCredit(creditValuesFromAccount(account));
    setFormFunding(fundingValuesFromAccount(account));
    setFormError(null);
    setDialogOpen(true);
  };

  const handleSubmit = async (event: FormEvent) => {
    event.preventDefault();
    if (!account) return;
    const trimmed = formName.trim();
    if (!trimmed) return;
    if (formType === "credit") {
      const creditError = creditValuesError(formCredit);
      if (creditError) {
        setFormError(creditError);
        return;
      }
    }
    if (formType === "card" && formFunding.fundingEnabled && !formFunding.fundingAccountId) {
      setFormError("Укажите счёт-источник для авто-пополнения карты");
      return;
    }
    setSaving(true);
    setFormError(null);
    try {
      await api.updateAccount(account.id, {
        name: trimmed,
        type: formType,
        initialBalance: noInitialBalance ? "0" : formInitial || "0",
        isArchived: formArchived,
        ...(formType === "savings" ? interestPayload(formInterest) : {}),
        ...(formType === "split" ? splitPayload(formSplit) : {}),
        ...(formType === "credit_card" ? creditCardPayload(formCreditCard) : {}),
        ...(formType === "credit" ? creditPayload(formCredit) : {}),
        ...(formType === "card" ? fundingPayload(formFunding) : {}),
      });
      toast.success("Счёт обновлён");
      setDialogOpen(false);
      await load();
    } catch (err) {
      setFormError(err instanceof ApiError ? err.message : "Не удалось обновить счёт");
    } finally {
      setSaving(false);
    }
  };

  const openTxEdit = (transaction: Transaction) => {
    setEditingTxId(transaction.id);
    setTxCategoryId(String(transaction.categoryId));
    setTxAmount(transaction.amount);
    // «2026-12-25T14:30:00» → «2026-12-25T14:30» (datetime-local)
    setTxOccurredAt(transaction.occurredAt.slice(0, 16));
    setTxComment(transaction.comment ?? "");
    setTxMcc(transaction.mcc ?? "");
    setTxError(null);
    setTxDialogOpen(true);
  };

  const handleTxSubmit = async (event: FormEvent) => {
    event.preventDefault();
    if (editingTxId === null) return;
    const categoryId = Number(txCategoryId);
    const amount = Number(txAmount);
    if (!Number.isFinite(categoryId) || categoryId <= 0) {
      setTxError("Выберите категорию");
      return;
    }
    if (!Number.isFinite(amount) || amount <= 0) {
      setTxError("Сумма должна быть больше нуля");
      return;
    }
    const mcc = txMcc.trim();
    if (mcc !== "" && !/^\d{4}$/.test(mcc)) {
      setTxError("MCC — ровно 4 цифры (или оставьте поле пустым)");
      return;
    }
    setTxSaving(true);
    setTxError(null);
    try {
      await api.updateTransaction(editingTxId, {
        categoryId,
        amount: txAmount,
        occurredAt: txOccurredAt.length === 16 ? `${txOccurredAt}:00` : txOccurredAt,
        comment: txComment.trim() ? txComment.trim() : null,
        mcc: mcc === "" ? null : mcc,
      });
      toast.success("Операция обновлена");
      setTxDialogOpen(false);
      await load();
    } catch (err) {
      setTxError(err instanceof ApiError ? err.message : "Не удалось обновить операцию");
    } finally {
      setTxSaving(false);
    }
  };

  const handleDeleteAccount = async () => {
    if (!account) return;
    if (!window.confirm(`Удалить счёт «${account.name}»?`)) return;
    setBusyId(account.id);
    setError(null);
    try {
      await api.deleteAccount(account.id);
      toast.success("Счёт удалён");
      navigate("/accounting/accounts");
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Не удалось удалить счёт");
    } finally {
      setBusyId(null);
    }
  };

  const handleDeleteTransaction = async (transactionId: number) => {
    if (!window.confirm("Удалить операцию?")) return;
    setBusyId(transactionId);
    setError(null);
    try {
      await api.deleteTransaction(transactionId);
      toast.success("Операция удалена");
      await load();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Не удалось удалить операцию");
    } finally {
      setBusyId(null);
    }
  };

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="space-y-1">
          <Link
            to="/accounting/accounts"
            className="inline-flex items-center gap-1 text-sm text-muted-foreground transition-colors hover:text-foreground"
          >
            <ArrowLeft size={16} />
            Счета
          </Link>
          <div className="flex items-center gap-2">
            <span
              className="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg bg-muted text-muted-foreground"
              aria-hidden="true"
            >
              <TypeIcon size={18} />
            </span>
            <h1 className="m-0 text-2xl font-semibold tracking-tight">
              {account ? account.name : loading ? "…" : "Счёт"}
            </h1>
            {account?.isArchived && (
              <Badge
                variant="outline"
                className="border-transparent bg-muted font-normal text-muted-foreground"
              >
                В архиве
              </Badge>
            )}
            {account?.graceBurned && (
              <Badge variant="secondary" className="bg-destructive/10 text-destructive">
                Грейс сгорел
              </Badge>
            )}
            {account?.type === "card" && account.fundingAccountId !== null && (
              <Badge
                variant="secondary"
                className={
                  account.fundingEnabled
                    ? "bg-primary/10 text-primary"
                    : "bg-muted text-muted-foreground"
                }
                title={
                  account.fundingEnabled
                    ? "При нехватке средств на расход или перевод недостающее переводится с этого счёта"
                    : "Авто-пополнение выключено"
                }
              >
                Авто-пополнение:{" "}
                {account.fundingEnabled
                  ? (fundingSource?.name ?? `#${account.fundingAccountId}`)
                  : "выкл"}
              </Badge>
            )}
          </div>
          <p className="m-0 text-sm text-muted-foreground">
            {typeMeta.label}
            {account && !isCredit && !isCreditCard
              ? ` · открыт с остатком ${formatMoney(account.initialBalance)} ₽`
              : ""}
          </p>
        </div>

        {account && (
          <div className="flex items-center gap-2">
            <Button type="button" variant="outline" onClick={openEdit}>
              <Pencil />
              Редактировать
            </Button>
            <Button
              type="button"
              variant="ghost"
              size="icon"
              className="text-muted-foreground hover:text-destructive"
              title="Удалить счёт"
              aria-label="Удалить счёт"
              disabled={busyId === account.id}
              onClick={() => void handleDeleteAccount()}
            >
              <Trash2 />
            </Button>
          </div>
        )}
      </div>

      {error && (
        <div
          role="alert"
          className="rounded-lg border border-destructive/40 bg-destructive/10 px-4 py-3 text-sm text-destructive"
        >
          {error}
        </div>
      )}

      {loading ? (
        <div className="space-y-4">
          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
            {Array.from({ length: 4 }, (_, index) => (
              <Skeleton key={index} className="h-[78px] w-full rounded-xl" />
            ))}
          </div>
          <Skeleton className="h-[220px] w-full rounded-xl" />
        </div>
      ) : notFound || !account ? (
        <Card>
          <CardContent className="p-5">
            <div className="flex h-[180px] flex-col items-center justify-center gap-3 rounded-md border border-dashed text-sm text-muted-foreground">
              Счёт не найден.
              <Button asChild variant="outline" size="sm">
                <Link to="/accounting/accounts">К списку счетов</Link>
              </Button>
            </div>
          </CardContent>
        </Card>
      ) : (
        <>
          {isSplit && (
            <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
              <Tile
                label="Кредитный лимит"
                value={formatMoney(account.creditLimit ?? "0")}
                Icon={Split}
              />
              <Tile
                label="Долг"
                value={formatMoney(account.debt ?? "0")}
                Icon={ArrowDownLeft}
                tone={Number(account.debt ?? 0) > 0 ? "expense" : undefined}
              />
              <Tile
                label="Доступно"
                value={formatMoney(account.available ?? "0")}
                Icon={Wallet}
              />
              <Tile
                label={
                  account.nearestPaymentDate
                    ? `Ближайший платёж · ${formatDayMonth(account.nearestPaymentDate)}`
                    : "Ближайший платёж"
                }
                value={
                  account.nearestPaymentDate
                    ? formatMoney(account.nearestPaymentAmount ?? "0")
                    : "—"
                }
                Icon={ArrowUpRight}
              />
            </div>
          )}

          {isCreditCard && (
            <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
              <Tile
                label="Кредитный лимит"
                value={formatMoney(account.creditLimit ?? "0")}
                Icon={CreditCard}
              />
              <Tile
                label="Долг"
                value={formatMoney(account.debt ?? "0")}
                Icon={ArrowDownLeft}
                tone={Number(account.debt ?? 0) > 0 ? "expense" : undefined}
              />
              <Tile
                label="Доступно"
                value={formatMoney(account.available ?? "0")}
                Icon={Wallet}
                tone={Number(account.available ?? 0) < 0 ? "expense" : undefined}
              />
              <Tile
                label={
                  account.nearestPaymentDate
                    ? `Платёж ${formatDayMonth(account.nearestPaymentDate)}`
                    : "Ближайший платёж"
                }
                value={
                  account.nearestPaymentDate
                    ? formatMoney(account.nearestPaymentAmount ?? "0")
                    : "—"
                }
                Icon={ArrowUpRight}
              />
            </div>
          )}

          {isCredit && (
            <>
              <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
                <Tile
                  label="Сумма кредита"
                  value={formatMoney(account.creditLimit ?? "0")}
                  Icon={Landmark}
                />
                <Tile
                  label="Остаток долга"
                  value={formatMoney(account.debt ?? "0")}
                  Icon={ArrowDownLeft}
                  tone={Number(account.debt ?? 0) > 0 ? "expense" : undefined}
                />
                <Tile
                  label="Выплачено"
                  value={formatMoney(account.paidAmount ?? "0")}
                  Icon={ArrowUpRight}
                  tone="income"
                />
                <Tile
                  label={
                    account.paymentType === "differentiated"
                      ? "Первый платёж"
                      : "Ежемесячный платёж"
                  }
                  value={formatMoney(account.monthlyPayment ?? "0")}
                  Icon={Percent}
                />
              </div>
              <Card>
                <CardContent className="space-y-2 p-4">
                  <div className="flex items-center justify-between gap-3">
                    <div className="text-xs text-muted-foreground">Прогресс погашения</div>
                    <div className="text-lg font-semibold tabular-nums tracking-tight">
                      {Math.min(100, Math.max(0, account.progress ?? 0)).toFixed(0)}%
                    </div>
                  </div>
                  <Progress
                    value={Math.min(100, Math.max(0, account.progress ?? 0))}
                    aria-label="Прогресс погашения кредита"
                  />
                  <div className="text-xs text-muted-foreground">
                    {account.paymentsPaid ?? 0}/{account.paymentsTotal ?? 0} платежей ·
                    начислено процентов {formatMoney(account.paidInterest ?? "0")} ₽ из{" "}
                    {formatMoney(account.totalInterest ?? "0")} ₽
                  </div>
                </CardContent>
              </Card>
            </>
          )}

          {!isSplit && !isCreditCard && !isCredit && (
          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
            <Tile
              label="Текущий баланс"
              value={formatMoney(account.balance)}
              Icon={Wallet}
              tone={Number(account.balance) < 0 ? "expense" : undefined}
            />
            <Tile
              label="Начальный остаток"
              value={formatMoney(account.initialBalance)}
              Icon={TypeIcon}
            />
            <Tile
              label="Поступления"
              value={formatMoney(data?.sumIncome ?? "0")}
              Icon={ArrowUpRight}
              tone="income"
            />
            <Tile
              label="Списания"
              value={formatMoney(data?.sumExpense ?? "0")}
              Icon={ArrowDownLeft}
              tone="expense"
            />
          </div>
          )}

          {isSplit && (
            <SplitAccountPanel
              account={account}
              sourceAccounts={paymentCandidates}
              categories={expenseCategories}
              onChanged={load}
            />
          )}

          {isCreditCard && <CreditCardPanel account={account} onChanged={load} />}

          {(account.type === "card" || isCreditCard) && (
            <BonusPanel
              account={account}
              categories={expenseCategories}
              transactions={data?.items ?? []}
              onChanged={load}
            />
          )}

          {isCredit && (
            <CreditPanel account={account} sourceAccounts={creditPaymentCandidates} onChanged={load} />
          )}

          {isSavings && (
            <Card>
              <CardContent className="space-y-4 p-4">
                <div className="flex items-center gap-2">
                  <span
                    className="flex h-8 w-8 items-center justify-center rounded-md bg-income/10 text-income"
                    aria-hidden="true"
                  >
                    <Percent size={16} />
                  </span>
                  <div className="min-w-0 flex-1">
                    <div className="font-medium">Проценты</div>
                    <div className="text-xs text-muted-foreground">
                      Начисление раз в день за прошедший день; ставки — % годовых
                    </div>
                  </div>
                  {interestActive && (
                    <Badge
                      variant="secondary"
                      className="bg-income/10 text-income"
                      title={
                        interestActive.mode === "promo"
                          ? "Действует промо-ставка"
                          : "Действует базовая ставка"
                      }
                    >
                      {interestActive.mode === "promo" ? "Промо " : ""}
                      {Number(interestActive.rate)}% годовых
                    </Badge>
                  )}
                </div>

                <div className="grid gap-3 sm:grid-cols-3">
                  <div className="space-y-0.5">
                    <div className="text-xs text-muted-foreground">Базовая ставка</div>
                    <div className="font-medium tabular-nums">
                      {rateText(account.interestRate)}
                    </div>
                  </div>
                  <div className="space-y-0.5">
                    <div className="text-xs text-muted-foreground">Промо-ставка</div>
                    <div className="font-medium tabular-nums">
                      {rateText(account.interestRatePromo)}
                      {account.promoUntil && (
                        <span className="ml-1 text-xs font-normal text-muted-foreground">
                          до {formatDayMonth(account.promoUntil)}
                        </span>
                      )}
                    </div>
                  </div>
                  <div className="space-y-0.5">
                    <div className="text-xs text-muted-foreground">Условная ставка</div>
                    <div className="font-medium tabular-nums">
                      {rateText(account.interestRateConditional)}
                    </div>
                  </div>
                </div>

                {account.conditionAccountId !== null && (
                  <div className="rounded-lg border bg-muted/30 px-3 py-2 text-sm">
                    <span className="text-muted-foreground">Условие: </span>
                    {account.conditionType === "daily_spend" || account.conditionType === null
                      ? "расход по счёту "
                      : "счёт "}
                    <span className="font-medium">
                      {conditionAccount ? conditionAccount.name : `#${account.conditionAccountId}`}
                    </span>
                    {account.conditionAmount !== null
                      ? ` на сумму от ${formatMoney(account.conditionAmount)} ₽ за день`
                      : " за день (любая сумма)"}
                  </div>
                )}

                <div className="grid gap-3 sm:grid-cols-2">
                  {[account.interestRate, account.interestRateConditional].map((rate, index) => {
                    const preview = forecast(rate);
                    if (!preview) return null;
                    return (
                      <div key={index} className="rounded-lg border bg-muted/30 px-3 py-2 text-sm">
                        <div className="text-xs text-muted-foreground">
                          {index === 0 ? "Прогноз по базовой" : "Прогноз по условной"}
                        </div>
                        <div className="font-medium tabular-nums">
                          +{formatMoney(String(preview.perDay))} ₽ / день
                          <span className="ml-2 text-xs font-normal text-muted-foreground">
                            ≈ {formatMoney(String(preview.perMonth))} ₽ / 30 дней
                          </span>
                        </div>
                      </div>
                    );
                  })}
                </div>

                <div className="space-y-2 border-t pt-3">
                  <div className="flex items-center justify-between gap-2">
                    <div className="text-sm font-medium">История начислений</div>
                    {interestHistory.length > 0 && (
                      <div className="text-xs text-muted-foreground">
                        Всего: {formatMoney(String(interestTotal))} ₽
                      </div>
                    )}
                  </div>

                  {interestHistory.length === 0 ? (
                    <div className="rounded-md border border-dashed px-3 py-4 text-center text-xs text-muted-foreground">
                      Начислений пока нет. Проценты начисляются раз в день за прошедший день — на
                      остаток на начало следующего дня.
                    </div>
                  ) : (
                    <div className="space-y-1">
                      {interestHistory.slice(0, 10).map((item) => (
                        <div
                          key={item.id}
                          className="flex items-center justify-between gap-2 rounded-md px-2 py-1 text-sm hover:bg-muted/40"
                        >
                          <span className="truncate text-muted-foreground">
                            {item.comment ?? formatDayMonth(item.occurredAt.slice(0, 10))}
                          </span>
                          <span className="flex shrink-0 items-center gap-1">
                            <span className="font-medium tabular-nums text-income">
                              +{formatMoney(item.amount)} ₽
                            </span>
                            <Button
                              type="button"
                              variant="ghost"
                              size="icon"
                              className="h-7 w-7 text-muted-foreground"
                              title="Редактировать начисление"
                              aria-label="Редактировать начисление"
                              onClick={() => openTxEdit(item)}
                            >
                              <Pencil size={14} />
                            </Button>
                          </span>
                        </div>
                      ))}
                    </div>
                  )}
                </div>
              </CardContent>
            </Card>
          )}

          <Card>
            <CardContent className="p-0">
              <div className="flex items-center justify-between gap-2 border-b px-4 py-3">
                <div className="font-medium">Операции по счёту</div>
                <div className="text-xs text-muted-foreground">
                  {data ? `Всего операций: ${data.total}` : ""}
                </div>
              </div>

              {!data || data.items.length === 0 ? (
                <div className="m-4 flex h-[140px] items-center justify-center rounded-md border border-dashed text-sm text-muted-foreground">
                  Операций по этому счёту нет.
                </div>
              ) : (
                <>
                  <div>
                    {data.items.map((transaction) => {
                      const category =
                        transaction.categoryId !== null
                          ? categories.get(transaction.categoryId)
                          : undefined;
                      const isTransfer = transaction.kind === "transfer";
                      const isIncome = transaction.kind === "income";
                      const locked = isLockedTransaction(transaction);
                      const creditLocked = isCreditSource(transaction);
                      const bonusLocked = isBonusSource(transaction);
                      // Перевод: списание с этого счёта → «в», иначе «из» счёта-источника.
                      const transferOut = isTransfer && transaction.accountId === account.id;
                      const otherAccount = isTransfer
                        ? accountMap.get(
                            (transferOut
                              ? transaction.toAccountId
                              : transaction.accountId) ?? -1,
                          )
                        : undefined;
                      const editLockedHint = locked
                        ? creditLocked
                          ? CREDIT_EDIT_LOCKED
                          : bonusLocked
                            ? BONUS_EDIT_LOCKED
                            : SPLIT_EDIT_LOCKED
                        : isTransfer
                          ? TRANSFER_EDIT_LOCKED
                          : null;
                      return (
                        <div
                          key={transaction.id}
                          className="flex items-center gap-3 border-b px-4 py-3 last:border-b-0"
                        >
                          <CategoryIcon
                            icon={isTransfer ? "arrow-left-right" : category?.icon}
                            color={category?.color}
                            kind={transaction.kind}
                            size="sm"
                          />
                          <div className="min-w-0 flex-1">
                            <div className="flex items-center gap-1.5 font-medium">
                              <span className="truncate">
                                {isTransfer
                                  ? otherAccount
                                    ? `Перевод ${transferOut ? "в" : "из"} «${otherAccount.name}»`
                                    : "Перевод"
                                  : (category?.name ?? `Категория #${transaction.categoryId}`)}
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
                                      ? "Операция создана кредитом — правьте её в разделе «Кредит»"
                                      : bonusLocked
                                        ? "Операция бонусной программы — правьте её в блоке «Кэшбэк»"
                                        : "Операция создана сплитом — правьте её в блоке сплита"
                                  }
                                >
                                  {creditLocked ? "Кредит" : bonusLocked ? "Кэшбэк" : "Сплит"}
                                </Badge>
                              )}
                            </div>
                            <div className="truncate text-xs text-muted-foreground">
                              {formatOccurredAt(transaction.occurredAt)}
                              {transaction.comment ? ` · ${transaction.comment}` : ""}
                              {transaction.mcc ? ` · MCC ${transaction.mcc}` : ""}
                            </div>
                          </div>
                          <div
                            className={cn(
                              "shrink-0 font-semibold tabular-nums",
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
                            className="shrink-0 text-muted-foreground"
                            lockedHint={editLockedHint}
                            actionTitle="Редактировать операцию"
                            aria-label="Редактировать операцию"
                            onAction={() => openTxEdit(transaction)}
                          >
                            <Pencil />
                          </LockedActionButton>
                          <LockedActionButton
                            variant="ghost"
                            size="icon"
                            className="shrink-0 text-muted-foreground hover:text-destructive"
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
                            disabled={busyId === transaction.id}
                            onAction={() => void handleDeleteTransaction(transaction.id)}
                          >
                            <Trash2 />
                          </LockedActionButton>
                        </div>
                      );
                    })}
                  </div>

                  {data.items.length < data.total && (
                    <div className="flex justify-center p-3">
                      <Button
                        type="button"
                        variant="outline"
                        size="sm"
                        disabled={loadingMore}
                        onClick={() => void loadMore()}
                      >
                        {loadingMore ? "Загружаем…" : "Показать ещё"}
                      </Button>
                    </div>
                  )}
                </>
              )}
            </CardContent>
          </Card>
        </>
      )}

      <Dialog
        open={dialogOpen}
        onOpenChange={(open) => {
          setDialogOpen(open);
          if (!open) setFormError(null);
        }}
      >
        <DialogContent className="max-h-[90vh] overflow-y-auto sm:max-w-xl">
          <DialogHeader>
            <DialogTitle>Редактировать счёт</DialogTitle>
            <DialogDescription>
              Название, тип, начальный остаток и архив
              {formType === "savings" ? ", ставки и условие начисления процентов" : ""}
              {formType === "split" ? ", кредитный лимит и счёт для платежей" : ""}
              {formType === "credit_card"
                ? ", кредитный лимит, лимит переводов и счёт для погашений"
                : ""}
              {formType === "credit"
                ? ", сумма, ставка, срок, тип платежей, дата первого платежа и счёт для платежей"
                : ""}
            </DialogDescription>
          </DialogHeader>

          <form onSubmit={handleSubmit} className="space-y-4">
            <div className="space-y-1.5">
              <Label htmlFor="acc-edit-name">Название</Label>
              <Input
                id="acc-edit-name"
                required
                maxLength={120}
                value={formName}
                onChange={(e) => setFormName(e.target.value)}
              />
            </div>

            <div
              className={cn("grid gap-4", noInitialBalance ? "sm:grid-cols-1" : "sm:grid-cols-2")}
            >
              <div className="space-y-1.5">
                <Label htmlFor="acc-edit-type">Тип</Label>
                <Select value={formType} onValueChange={(value) => setFormType(value as AccountType)}>
                  <SelectTrigger id="acc-edit-type" aria-label="Тип счёта">
                    <SelectValue />
                  </SelectTrigger>
                  <SelectContent>
                    {ACCOUNT_TYPES.map((item) => (
                      <SelectItem key={item.value} value={item.value}>
                        <span className="flex items-center gap-2">
                          <item.Icon size={16} aria-hidden="true" />
                          {item.label}
                        </span>
                      </SelectItem>
                    ))}
                  </SelectContent>
                </Select>
              </div>

              {!noInitialBalance && (
                <div className="space-y-1.5">
                  <Label htmlFor="acc-edit-initial">Начальный остаток, ₽</Label>
                  <Input
                    id="acc-edit-initial"
                    type="number"
                    step="0.01"
                    value={formInitial}
                    onChange={(e) => setFormInitial(e.target.value)}
                  />
                </div>
              )}
            </div>

            <div className="flex items-center gap-2">
              <Switch
                id="acc-edit-archived"
                checked={formArchived}
                onCheckedChange={setFormArchived}
              />
              <Label htmlFor="acc-edit-archived" className="font-normal text-muted-foreground">
                В архиве
              </Label>
            </div>

            {formType === "savings" && (
              <InterestFields
                values={formInterest}
                onChange={(patch) => setFormInterest((prev) => ({ ...prev, ...patch }))}
                accounts={conditionCandidates}
                idPrefix="acc-edit"
              />
            )}

            {formType === "split" && (
              <SplitFields
                values={formSplit}
                onChange={(patch) => setFormSplit((prev) => ({ ...prev, ...patch }))}
                accounts={paymentCandidates}
                idPrefix="acc-edit"
              />
            )}

            {formType === "credit_card" && (
              <CreditCardFields
                values={formCreditCard}
                onChange={(patch) => setFormCreditCard((prev) => ({ ...prev, ...patch }))}
                accounts={creditCardPaymentCandidates}
                idPrefix="acc-edit"
              />
            )}

            {formType === "credit" && (
              <CreditFields
                values={formCredit}
                onChange={(patch) => setFormCredit((prev) => ({ ...prev, ...patch }))}
                accounts={creditPaymentCandidates}
                idPrefix="acc-edit"
              />
            )}

            {formType === "card" && (
              <FundingFields
                values={formFunding}
                onChange={(patch) => setFormFunding((prev) => ({ ...prev, ...patch }))}
                accounts={fundingCandidates}
                idPrefix="acc-edit"
              />
            )}

            {formError && (
              <div
                role="alert"
                className="rounded-lg border border-destructive/40 bg-destructive/10 px-4 py-3 text-sm text-destructive"
              >
                {formError}
              </div>
            )}

            <DialogFooter>
              <Button type="button" variant="outline" onClick={() => setDialogOpen(false)}>
                Отмена
              </Button>
              <Button type="submit" disabled={saving}>
                {saving ? "Сохраняем…" : "Сохранить"}
              </Button>
            </DialogFooter>
          </form>
        </DialogContent>
      </Dialog>

      <Dialog open={txDialogOpen} onOpenChange={setTxDialogOpen}>
        <DialogContent className="sm:max-w-md">
          <DialogHeader>
            <DialogTitle>Редактировать операцию</DialogTitle>
            <DialogDescription>
              Начисления процентов (пометка «%») тоже можно менять и удалять
            </DialogDescription>
          </DialogHeader>
          <form onSubmit={handleTxSubmit} className="space-y-4">
            <div className="space-y-1.5">
              <Label htmlFor="acc-tx-category">Категория</Label>
              <CategoryTreeSelect
                id="acc-tx-category"
                categories={categoryList}
                value={txCategoryId ? Number(txCategoryId) : null}
                onChange={(categoryId) =>
                  setTxCategoryId(categoryId != null ? String(categoryId) : "")
                }
                placeholder="Выберите категорию"
              />
            </div>

            <div className="grid gap-4 sm:grid-cols-2">
              <div className="space-y-1.5">
                <Label htmlFor="acc-tx-amount">Сумма, ₽</Label>
                <Input
                  id="acc-tx-amount"
                  required
                  type="number"
                  step="0.01"
                  min="0.01"
                  placeholder="0.00"
                  value={txAmount}
                  onChange={(e) => setTxAmount(e.target.value)}
                />
              </div>
              <div className="space-y-1.5">
                <Label htmlFor="acc-tx-occurred">Дата и время</Label>
                <Input
                  id="acc-tx-occurred"
                  required
                  type="datetime-local"
                  value={txOccurredAt}
                  onChange={(e) => setTxOccurredAt(e.target.value)}
                />
              </div>
            </div>

            <div className="space-y-1.5">
              <Label htmlFor="acc-tx-comment">Комментарий</Label>
              <Input
                id="acc-tx-comment"
                maxLength={500}
                placeholder="Необязательно"
                value={txComment}
                onChange={(e) => setTxComment(e.target.value)}
              />
            </div>

            <div className="space-y-1.5">
              <Label htmlFor="acc-tx-mcc">MCC</Label>
              <Input
                id="acc-tx-mcc"
                inputMode="numeric"
                maxLength={4}
                placeholder="Необязательно · 4 цифры"
                value={txMcc}
                onChange={(e) => setTxMcc(e.target.value)}
              />
              <p className="m-0 text-xs text-muted-foreground">
                Код категории покупки из выписки банка — по нему определяется категория кэшбэка.
              </p>
            </div>

            {txError && (
              <p role="alert" className="m-0 text-sm text-destructive">
                {txError}
              </p>
            )}

            <DialogFooter>
              <Button type="button" variant="outline" onClick={() => setTxDialogOpen(false)}>
                Отмена
              </Button>
              <Button type="submit" disabled={txSaving}>
                {txSaving ? "Сохраняем…" : "Сохранить"}
              </Button>
            </DialogFooter>
          </form>
        </DialogContent>
      </Dialog>
    </div>
  );
}
