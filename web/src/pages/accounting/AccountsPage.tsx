import {
  Banknote,
  ChevronRight,
  CreditCard,
  Landmark,
  PiggyBank,
  Plus,
  Split,
  Wallet,
} from "lucide-react";
import type { LucideIcon } from "lucide-react";
import { useCallback, useEffect, useMemo, useState } from "react";
import type { FormEvent, ReactNode } from "react";
import { Link } from "react-router-dom";
import { toast } from "sonner";
import * as api from "../../api/accounting";
import type { Account, AccountType } from "../../api/accounting";
import { ApiError } from "../../api/client";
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
import { Switch } from "@/components/ui/switch";
import { cn } from "@/lib/utils";
import {
  activeRateInfo,
  EMPTY_INTEREST_VALUES,
  interestPayload,
  InterestFields,
} from "../../components/InterestFields";
import type { InterestFormValues } from "../../components/InterestFields";
import {
  EMPTY_SPLIT_VALUES,
  splitPayload,
  SplitFields,
} from "../../components/SplitFields";
import type { SplitFormValues } from "../../components/SplitFields";
import {
  CreditCardFields,
  EMPTY_CREDIT_CARD_VALUES,
  creditCardPayload,
} from "../../components/CreditCardFields";
import type { CreditCardFormValues } from "../../components/CreditCardFields";
import {
  EMPTY_FUNDING_VALUES,
  fundingPayload,
  FundingFields,
} from "../../components/FundingFields";
import type { FundingFormValues } from "../../components/FundingFields";
import {
  CreditFields,
  EMPTY_CREDIT_VALUES,
  creditPayload,
  creditValuesError,
} from "../../components/CreditFields";
import type { CreditFormValues } from "../../components/CreditFields";
import { Progress } from "@/components/ui/progress";
import { formatDayMonth, formatMoney } from "../../utils/format";
import { accountTheme } from "../../lib/accountTheme";
import { bankLogoUrl, detectBankBrand } from "../../lib/bankLogos";

export interface AccountTypeMeta {
  value: AccountType;
  label: string;
  Icon: LucideIcon;
}

export const ACCOUNT_TYPES: AccountTypeMeta[] = [
  { value: "cash", label: "Наличные", Icon: Banknote },
  { value: "card", label: "Карта", Icon: CreditCard },
  { value: "savings", label: "Накопительный счёт", Icon: PiggyBank },
  { value: "split", label: "Сплит", Icon: Split },
  { value: "credit_card", label: "Кредитная карта", Icon: CreditCard },
  { value: "credit", label: "Кредит", Icon: Landmark },
];

const TYPE_BY_VALUE: Record<string, AccountTypeMeta> = Object.fromEntries(
  ACCOUNT_TYPES.map((item) => [item.value, item]),
);

/** Иконка и человекочитаемое название типа счёта (фолбэк — как пришло из API). */
export function accountTypeMeta(type: string): { Icon: LucideIcon; label: string } {
  const meta = TYPE_BY_VALUE[type];
  return meta ? { Icon: meta.Icon, label: meta.label } : { Icon: Landmark, label: type };
}

const RATE_BADGE_CLASS = "border-transparent bg-muted font-normal text-muted-foreground";

/** Ставки накопительного счёта: действующая, промо (до даты), условная. */
function SavingsRates({ account }: { account: Account }) {
  if (account.type !== "savings") return null;
  const active = activeRateInfo(account);
  const promoUntil = account.promoUntil ? formatDayMonth(account.promoUntil) : null;

  return (
    <div className="flex flex-wrap items-center gap-1.5 pt-1">
      {active ? (
        <Badge
          variant="outline"
          className="border-transparent bg-primary/10 font-medium text-primary"
        >
          {active.mode === "promo" ? `промо ${Number(active.rate)}%` : `${Number(active.rate)}% годовых`}
        </Badge>
      ) : (
        <Badge variant="outline" className={RATE_BADGE_CLASS}>
          Ставка не задана
        </Badge>
      )}
      {active?.mode === "promo" && promoUntil && (
        <span className="text-xs text-muted-foreground">до {promoUntil}</span>
      )}
      {account.promoUntil && active?.mode !== "promo" && promoUntil && (
        <span className="text-xs text-muted-foreground">промо истекло {promoUntil}</span>
      )}
      {account.interestRateConditional && account.conditionAccountId !== null && (
        <Badge variant="outline" className={RATE_BADGE_CLASS}>
          условная {Number(account.interestRateConditional)}%
        </Badge>
      )}
    </div>
  );
}

/** Сводка сплит-счёта: прогресс использования лимита (долг / лимит), ближайший платёж. */
function SplitSummary({ account }: { account: Account }) {
  if (account.type !== "split") return null;
  const theme = accountTheme("split");
  const limit = Number(account.creditLimit ?? 0);
  const debt = Number(account.debt ?? 0);
  const used = limit > 0 ? Math.min(100, Math.max(0, (debt / limit) * 100)) : 0;
  const nearest = account.nearestPaymentDate;

  return (
    <div className="space-y-1.5 pt-2">
      <Progress
        value={used}
        className="h-1.5"
        indicatorClassName={used >= 90 ? "bg-destructive" : theme.progress}
        aria-label={`Использовано ${used.toFixed(0)}% лимита`}
      />
      {nearest && (
        <div className="text-xs text-muted-foreground">
          Ближайший платёж {formatDayMonth(nearest)} —{" "}
          <span className="font-medium tabular-nums text-foreground">
            {formatMoney(account.nearestPaymentAmount ?? "0")} ₽
          </span>
        </div>
      )}
    </div>
  );
}

/**
 * Сводка кредитной карты: прогресс использования лимита (долг / лимит),
 * выписка 8-е и платёж 1-е, лимит переводов за расчётный месяц (8–7).
 */
function CreditCardSummary({ account }: { account: Account }) {
  if (account.type !== "credit_card") return null;
  const theme = accountTheme("credit_card");
  const limit = Number(account.creditLimit ?? 0);
  const debt = Number(account.debt ?? 0);
  const used = limit > 0 ? Math.min(100, Math.max(0, (debt / limit) * 100)) : 0;
  const transferProgress =
    account.transferLimitProgress === null
      ? null
      : Math.min(100, Math.max(0, account.transferLimitProgress));

  return (
    <div className="space-y-1.5 pt-2">
      <Progress
        value={used}
        className="h-1.5"
        indicatorClassName={used >= 90 ? "bg-destructive" : theme.progress}
        aria-label={`Использовано ${used.toFixed(0)}% лимита`}
      />
      <div className="flex flex-wrap items-center gap-x-3 gap-y-0.5 text-xs text-muted-foreground">
        <span>Выписка 8-е</span>
        <span>Платёж 1-е</span>
      </div>
      {account.transferLimit !== null && (
        <div className="space-y-1">
          <div className="flex flex-wrap items-center justify-between gap-x-2 gap-y-0.5 text-xs text-muted-foreground">
            <span>Переводы за расчётный месяц</span>
            <span>
              Осталось{" "}
              <span className="font-medium tabular-nums text-foreground">
                {formatMoney(account.transferLimitRemaining ?? "0")} ₽
              </span>{" "}
              из {formatMoney(account.transferLimit ?? "0")} ₽
            </span>
          </div>
          <Progress
            value={transferProgress ?? 0}
            className="h-1.5"
            indicatorClassName={
              (transferProgress ?? 0) >= 100 ? "bg-destructive" : undefined
            }
          />
        </div>
      )}
    </div>
  );
}

/**
 * Сводка счёта-кредита: прогресс погашения (выплачено / сумма кредита),
 * ставка, выплаченная сумма и ближайший платёж.
 */
function CreditSummary({ account }: { account: Account }) {
  if (account.type !== "credit") return null;
  const theme = accountTheme("credit");
  const progress = Math.min(100, Math.max(0, account.progress ?? 0));
  const nearest = account.nearestPaymentDate;

  return (
    <div className="space-y-1.5 pt-2">
      <Progress
        value={progress}
        className="h-1.5"
        indicatorClassName={theme.progress}
        aria-label={`Погашено ${progress.toFixed(0)}% кредита`}
      />
      <div className="flex flex-wrap items-center gap-x-3 gap-y-0.5 text-xs text-muted-foreground">
        <span>
          Ставка{" "}
          <span className="font-medium tabular-nums text-foreground">
            {Number(account.interestRate ?? 0)}%
          </span>
        </span>
        <span>
          Выплачено{" "}
          <span className="font-medium tabular-nums text-foreground">
            {formatMoney(account.paidAmount ?? "0")} ₽
          </span>
        </span>
        <span className="tabular-nums">{progress.toFixed(0)}% погашено</span>
      </div>
      {nearest && (
        <div className="text-xs text-muted-foreground">
          Ближайший платёж {formatDayMonth(nearest)} —{" "}
          <span className="font-medium tabular-nums text-foreground">
            {formatMoney(account.nearestPaymentAmount ?? "0")} ₽
          </span>
        </div>
      )}
    </div>
  );
}

/** Компактный бейдж-чип карточки счёта. */
function Chip({
  children,
  className,
  title,
}: {
  children: ReactNode;
  className?: string;
  title?: string;
}) {
  return (
    <Badge
      variant="outline"
      title={title}
      className={cn(
        "h-5 gap-1 border-transparent px-2 py-0 text-[11px] font-medium tabular-nums",
        className,
      )}
    >
      {children}
    </Badge>
  );
}

/** Значение внутри чипа: контрастнее подписи, цифры табличные. */
function ChipValue({ children, className }: { children: ReactNode; className?: string }) {
  return <span className={cn("font-semibold text-foreground", className)}>{children}</span>;
}

/**
 * Бейджи карточки счёта: тип («Кредитка», «Сплит», «Кредит», «Накопительный счёт»)
 * и ключевые суммы — долг/лимит/грейс, доступно, остаток/платёж, бонусы.
 */
function AccountChips({ account, accounts }: { account: Account; accounts: Account[] }) {
  const theme = accountTheme(account.type);
  const { label } = accountTypeMeta(account.type);
  const chips: ReactNode[] = [];

  if (account.type === "credit_card") {
    chips.push(
      <Chip key="debt" className={theme.chip} title="Долг по карте / кредитный лимит">
        Долг{" "}
        <ChipValue className="dark:text-expense">
          {formatMoney(account.debt ?? "0")} ₽
        </ChipValue>
        <span>/ {formatMoney(account.creditLimit ?? "0")} ₽</span>
      </Chip>,
      <Chip key="available" className={theme.chip} title="Доступный остаток лимита">
        Доступно{" "}
        <ChipValue
          className={
            Number(account.available ?? 0) < 0 ? "text-expense" : "dark:text-income"
          }
        >
          {formatMoney(account.available ?? "0")} ₽
        </ChipValue>
      </Chip>,
    );
    if (account.graceBurned) {
      chips.push(
        <Chip key="grace" className="bg-destructive/10 text-destructive">
          Грейс сгорел
        </Chip>,
      );
    } else if (account.graceDaysLeft !== null) {
      chips.push(
        <Chip
          key="grace"
          className={theme.chip}
          title="Дней льготного периода до даты платежа"
        >
          Грейс{" "}
          <ChipValue className="dark:text-amber-400">{account.graceDaysLeft} дн.</ChipValue>
        </Chip>,
      );
    }
  }

  if (account.type === "split") {
    chips.push(
      <Chip key="debt" className={theme.chip} title="Долг по сплиту / кредитный лимит">
        Долг{" "}
        <ChipValue className="dark:text-expense">
          {formatMoney(account.debt ?? "0")} ₽
        </ChipValue>
        <span>/ {formatMoney(account.creditLimit ?? "0")} ₽</span>
      </Chip>,
      <Chip key="available" className={theme.chip} title="Доступно по сплиту">
        Доступно{" "}
        <ChipValue className="dark:text-income">
          {formatMoney(account.available ?? "0")} ₽
        </ChipValue>
      </Chip>,
    );
  }

  if (account.type === "credit") {
    chips.push(
      <Chip key="debt" className={theme.chip} title="Остаток основного долга">
        Остаток{" "}
        <ChipValue className="dark:text-expense">
          {formatMoney(account.debt ?? "0")} ₽
        </ChipValue>
      </Chip>,
      <Chip key="payment" className={theme.chip} title="Ежемесячный платёж">
        Платёж <ChipValue>{formatMoney(account.monthlyPayment ?? "0")} ₽</ChipValue>
      </Chip>,
    );
  }

  if (account.type === "card" && account.fundingAccountId !== null) {
    const sourceName =
      accounts.find((item) => item.id === account.fundingAccountId)?.name ??
      `#${account.fundingAccountId}`;
    const fundingTitle = account.fundingEnabled
      ? `Авто-пополнение: при нехватке средств перевод с «${sourceName}»`
      : "Авто-пополнение выключено";
    chips.push(
      <Chip
        key="funding"
        className={
          account.fundingEnabled ? "border-transparent bg-primary/10 text-primary" : theme.chip
        }
        title={fundingTitle}
      >
        Авто-пополнение <ChipValue>{account.fundingEnabled ? sourceName : "выкл"}</ChipValue>
      </Chip>,
    );
  }

  if (account.bonusProgram) {
    const programLabel = account.bonusProgram === "yandex_pay" ? "Яндекс Пэй" : "Тинькофф";
    chips.push(
      <Chip
        key="bonus"
        className="border-transparent bg-income/10 text-income"
        title={`Бонусы программы ${programLabel}`}
      >
        Бонусы · {programLabel} <ChipValue>{account.bonusPoints ?? 0} б.</ChipValue>
      </Chip>,
    );
  }

  return (
    <div className="flex flex-wrap items-center gap-1.5 pt-1.5">
      <Badge
        variant="outline"
        className={cn("h-5 border-transparent px-2 py-0 text-[11px] font-medium", theme.badge)}
      >
        {label}
      </Badge>
      {chips}
    </div>
  );
}

/** Прогресс накопления: показывается, только если бэкенд отдал progress. */
function SavingsProgress({ account }: { account: Account }) {
  if (account.type !== "savings" || typeof account.progress !== "number") return null;
  const theme = accountTheme("savings");
  const value = Math.min(100, Math.max(0, account.progress));
  return (
    <div className="pt-2">
      <Progress
        value={value}
        className="h-1.5"
        indicatorClassName={theme.progress}
        aria-label={`Накоплено ${value.toFixed(0)}%`}
      />
    </div>
  );
}

export default function AccountsPage() {
  const [accounts, setAccounts] = useState<Account[]>([]);
  const [includeArchived, setIncludeArchived] = useState(false);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [dialogOpen, setDialogOpen] = useState(false);
  const [name, setName] = useState("");
  const [type, setType] = useState<AccountType>("cash");
  const [initialBalance, setInitialBalance] = useState("0");
  const [interestValues, setInterestValues] = useState<InterestFormValues>(
    EMPTY_INTEREST_VALUES,
  );
  const [splitValues, setSplitValues] = useState<SplitFormValues>(EMPTY_SPLIT_VALUES);
  const [creditCardValues, setCreditCardValues] = useState<CreditCardFormValues>(
    EMPTY_CREDIT_CARD_VALUES,
  );
  const [creditValues, setCreditValues] = useState<CreditFormValues>(EMPTY_CREDIT_VALUES);
  const [fundingValues, setFundingValues] = useState<FundingFormValues>(EMPTY_FUNDING_VALUES);
  const [formError, setFormError] = useState<string | null>(null);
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

  const activeAccounts = useMemo(
    () => accounts.filter((account) => !account.isArchived),
    [accounts],
  );

  const totalBalance = useMemo(
    () => activeAccounts.reduce((sum, account) => sum + Number(account.balance), 0),
    [activeAccounts],
  );

  const openCreate = () => {
    setName("");
    setType("cash");
    setInitialBalance("0");
    setInterestValues(EMPTY_INTEREST_VALUES);
    setSplitValues(EMPTY_SPLIT_VALUES);
    setCreditCardValues(EMPTY_CREDIT_CARD_VALUES);
    setCreditValues(EMPTY_CREDIT_VALUES);
    setFundingValues(EMPTY_FUNDING_VALUES);
    setFormError(null);
    setDialogOpen(true);
  };

  /** Счета, которые можно выбрать счётом-источником платежей по сплиту. */
  const paymentAccounts = useMemo(
    () => activeAccounts.filter((account) => account.type !== "split" && account.type !== "credit"),
    [activeAccounts],
  );

  /** Счета, которые можно выбрать счётом-источником погашений по кредитной карте. */
  const creditCardPaymentAccounts = useMemo(
    () =>
      activeAccounts.filter(
        (account) =>
          account.type !== "split" && account.type !== "credit_card" && account.type !== "credit",
      ),
    [activeAccounts],
  );

  /** Счета, которые можно выбрать счётом-источником платежей по кредиту. */
  const creditPaymentAccounts = useMemo(
    () =>
      activeAccounts.filter(
        (account) =>
          account.type !== "split" && account.type !== "credit_card" && account.type !== "credit",
      ),
    [activeAccounts],
  );

  /** Счета, которые можно выбрать счётом-источником авто-пополнения карты. */
  const fundingAccounts = useMemo(
    () => activeAccounts.filter((account) => account.type === "savings"),
    [activeAccounts],
  );

  /** У кредита и кредитной карты нет начального остатка: счёт открывается без денег. */
  const noInitialBalance = type === "credit" || type === "credit_card";

  const handleSubmit = async (event: FormEvent) => {
    event.preventDefault();
    const trimmed = name.trim();
    if (!trimmed) return;
    if (type === "split" && !splitValues.creditLimit.trim()) {
      setFormError("Для счёта «Сплит» укажите кредитный лимит");
      return;
    }
    if (type === "credit_card" && !creditCardValues.creditLimit.trim()) {
      setFormError("Для счёта «Кредитная карта» укажите кредитный лимит");
      return;
    }
    if (type === "credit") {
      const creditError = creditValuesError(creditValues);
      if (creditError) {
        setFormError(creditError);
        return;
      }
    }
    if (type === "card" && fundingValues.fundingEnabled && !fundingValues.fundingAccountId) {
      setFormError("Укажите счёт-источник для авто-пополнения карты");
      return;
    }
    setSaving(true);
    setFormError(null);
    try {
      await api.createAccount({
        name: trimmed,
        type,
        initialBalance: noInitialBalance ? "0" : initialBalance || "0",
        ...(type === "savings" ? interestPayload(interestValues) : {}),
        ...(type === "split" ? splitPayload(splitValues) : {}),
        ...(type === "credit_card" ? creditCardPayload(creditCardValues) : {}),
        ...(type === "credit" ? creditPayload(creditValues) : {}),
        ...(type === "card" ? fundingPayload(fundingValues) : {}),
      });
      toast.success("Счёт добавлен");
      setDialogOpen(false);
      await load();
    } catch (err) {
      setFormError(err instanceof ApiError ? err.message : "Не удалось создать счёт");
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="space-y-1">
          <h1 className="m-0 text-2xl font-semibold tracking-tight">Счета</h1>
          <p className="m-0 text-sm text-muted-foreground">
            Наличные, карты, накопительные счета, сплит, кредитные карты и кредиты — баланс
            считается по операциям
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-3">
          <div className="flex items-center gap-2">
            <Switch
              id="accounts-archived"
              checked={includeArchived}
              onCheckedChange={setIncludeArchived}
            />
            <Label htmlFor="accounts-archived" className="font-normal text-muted-foreground">
              Показать архивные
            </Label>
          </div>
          <Button type="button" onClick={openCreate}>
            <Plus />
            Новый счёт
          </Button>
        </div>
      </div>

      {error && (
        <div
          role="alert"
          className="rounded-lg border border-destructive/40 bg-destructive/10 px-4 py-3 text-sm text-destructive"
        >
          {error}
        </div>
      )}

      <Card>
        <CardContent className="flex items-center justify-between gap-3 p-5">
          <div className="min-w-0 space-y-1">
            <div className="text-sm text-muted-foreground">Общий баланс</div>
            <div
              className={cn(
                "truncate text-3xl font-semibold tabular-nums tracking-tight",
                totalBalance < 0 && "text-expense",
              )}
            >
              {formatMoney(totalBalance)} ₽
            </div>
            <div className="text-xs text-muted-foreground">
              По активным счетам: {activeAccounts.length}
            </div>
          </div>
          <span
            className="flex h-12 w-12 shrink-0 items-center justify-center rounded-lg bg-primary/10 text-primary"
            aria-hidden="true"
          >
            <Wallet size={22} />
          </span>
        </CardContent>
      </Card>

      {loading ? (
        <div className="grid gap-3 sm:grid-cols-2">
          {Array.from({ length: 4 }, (_, index) => (
            <Skeleton key={index} className="h-[76px] w-full rounded-xl" />
          ))}
        </div>
      ) : accounts.length === 0 ? (
        <Card>
          <CardContent className="p-5">
            <div className="flex h-[180px] items-center justify-center rounded-md border border-dashed text-sm text-muted-foreground">
              Счетов пока нет — нажмите «Новый счёт», чтобы добавить первый.
            </div>
          </CardContent>
        </Card>
      ) : (
        <div className="grid gap-3 sm:grid-cols-2">
          {accounts.map((account) => {
            const { Icon } = accountTypeMeta(account.type);
            const theme = accountTheme(account.type);
            const brand = detectBankBrand(account);
            return (
              <Link
                key={account.id}
                to={`/accounting/accounts/${account.id}`}
                className={cn(
                  "group relative flex items-center gap-3 overflow-hidden rounded-xl border bg-card p-4 pl-5 text-card-foreground shadow-sm transition-all duration-200 hover:-translate-y-0.5 hover:shadow-md focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring",
                  theme.wash,
                  theme.hoverBorder,
                  account.isArchived && "opacity-60",
                )}
              >
                <span
                  className={cn("absolute inset-y-0 left-0 w-1", theme.accent)}
                  aria-hidden="true"
                />
                <span
                  className={cn(
                    "flex h-11 w-11 shrink-0 items-center justify-center overflow-hidden rounded-lg",
                    brand
                      ? "bg-white ring-1 ring-border dark:bg-muted"
                      : theme.iconTile,
                  )}
                  aria-hidden="true"
                >
                  {brand ? (
                    <img
                      src={bankLogoUrl(brand.id)}
                      alt=""
                      title={brand.title}
                      className="h-9 w-9"
                      loading="lazy"
                    />
                  ) : (
                    <Icon size={20} />
                  )}
                </span>
                <div className="min-w-0 flex-1">
                  <div className="flex items-center gap-2">
                    <span className="truncate font-medium">{account.name}</span>
                    {account.isArchived && (
                      <Badge
                        variant="outline"
                        className="border-transparent bg-muted font-normal text-muted-foreground"
                      >
                        В архиве
                      </Badge>
                    )}
                  </div>
                  <AccountChips account={account} accounts={accounts} />
                  <SavingsRates account={account} />
                  <SavingsProgress account={account} />
                  <SplitSummary account={account} />
                  <CreditCardSummary account={account} />
                  <CreditSummary account={account} />
                </div>
                <div
                  className={cn(
                    "shrink-0 text-right font-semibold tabular-nums",
                    Number(account.balance) < 0 && "text-expense",
                  )}
                >
                  {formatMoney(account.balance)} ₽
                </div>
                <ChevronRight
                  size={18}
                  className="shrink-0 text-muted-foreground transition-transform group-hover:translate-x-0.5"
                  aria-hidden="true"
                />
              </Link>
            );
          })}
        </div>
      )}

      <Dialog
        open={dialogOpen}
        onOpenChange={(open) => {
          setDialogOpen(open);
          if (!open) setFormError(null);
        }}
      >
        <DialogContent
          className={cn(
            "max-h-[90vh] overflow-y-auto",
            type === "savings" ||
            type === "split" ||
            type === "credit_card" ||
            type === "credit" ||
            type === "card"
              ? "sm:max-w-2xl"
              : "sm:max-w-md",
          )}
        >
          <DialogHeader>
            <DialogTitle>Новый счёт</DialogTitle>
            <DialogDescription>
              {noInitialBalance
                ? "Название, тип и условия"
                : "Название, тип и начальный остаток на момент открытия"}
            </DialogDescription>
          </DialogHeader>

          <form onSubmit={handleSubmit} className="space-y-4">
            <div className="space-y-1.5">
              <Label htmlFor="acc-name">Название</Label>
              <Input
                id="acc-name"
                required
                maxLength={120}
                placeholder="Например, Наличные"
                value={name}
                onChange={(e) => setName(e.target.value)}
              />
            </div>

            <div
              className={cn("grid gap-4", noInitialBalance ? "sm:grid-cols-1" : "sm:grid-cols-2")}
            >
              <div className="space-y-1.5">
                <Label htmlFor="acc-type">Тип</Label>
                <Select value={type} onValueChange={(value) => setType(value as AccountType)}>
                  <SelectTrigger id="acc-type" aria-label="Тип счёта">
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
                  <Label htmlFor="acc-initial">Начальный остаток, ₽</Label>
                  <Input
                    id="acc-initial"
                    type="number"
                    step="0.01"
                    value={initialBalance}
                    onChange={(e) => setInitialBalance(e.target.value)}
                  />
                </div>
              )}
            </div>

            {type === "savings" && (
              <InterestFields
                values={interestValues}
                onChange={(patch) =>
                  setInterestValues((prev) => ({ ...prev, ...patch }))
                }
                accounts={activeAccounts}
                idPrefix="acc-new"
              />
            )}

            {type === "split" && (
              <SplitFields
                values={splitValues}
                onChange={(patch) =>
                  setSplitValues((prev) => ({ ...prev, ...patch }))
                }
                accounts={paymentAccounts}
                idPrefix="acc-new"
              />
            )}

            {type === "credit_card" && (
              <CreditCardFields
                values={creditCardValues}
                onChange={(patch) =>
                  setCreditCardValues((prev) => ({ ...prev, ...patch }))
                }
                accounts={creditCardPaymentAccounts}
                idPrefix="acc-new"
              />
            )}

            {type === "credit" && (
              <CreditFields
                values={creditValues}
                onChange={(patch) =>
                  setCreditValues((prev) => ({ ...prev, ...patch }))
                }
                accounts={creditPaymentAccounts}
                idPrefix="acc-new"
              />
            )}

            {type === "card" && (
              <FundingFields
                values={fundingValues}
                onChange={(patch) =>
                  setFundingValues((prev) => ({ ...prev, ...patch }))
                }
                accounts={fundingAccounts}
                idPrefix="acc-new"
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
                {saving ? "Сохраняем…" : "Добавить счёт"}
              </Button>
            </DialogFooter>
          </form>
        </DialogContent>
      </Dialog>
    </div>
  );
}
