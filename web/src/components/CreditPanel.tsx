import { CalendarClock, Landmark } from "lucide-react";
import { useCallback, useEffect, useMemo, useState } from "react";
import type { FormEvent } from "react";
import { toast } from "sonner";
import * as api from "../api/accounting";
import type {
  Account,
  CreditDetail,
  CreditPayment,
  CreditPrepayStrategy,
} from "../api/accounting";
import { ApiError } from "../api/client";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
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
import { Progress } from "@/components/ui/progress";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { formatDayMonth, formatMoney, todayIso } from "../utils/format";

const PAYMENT_TYPE_LABEL: Record<string, string> = {
  annuity: "Аннуитет — равные платежи",
  differentiated: "Дифференцированный — платёж уменьшается",
};

/** Подписи операций, созданных кредитом (по source). */
const CREDIT_OPERATION_LABEL: Record<string, string> = {
  credit_disbursement: "Выдача кредита",
  credit_payment: "Основной долг",
  credit_interest: "Проценты",
};

/** Счёт-источник по умолчанию: paymentAccountId кредита или первый доступный. */
function defaultSourceId(account: Account, sourceAccounts: Account[]): string {
  const preferred = account.paymentAccountId;
  if (preferred !== null && sourceAccounts.some((item) => item.id === preferred)) {
    return String(preferred);
  }
  return sourceAccounts.length > 0 ? String(sourceAccounts[0].id) : "";
}

function errorBox(message: string) {
  return (
    <div
      role="alert"
      className="rounded-lg border border-destructive/40 bg-destructive/10 px-4 py-3 text-sm text-destructive"
    >
      {message}
    </div>
  );
}

function SourceAccountField({
  id,
  value,
  onChange,
  accounts,
}: {
  id: string;
  value: string;
  onChange: (value: string) => void;
  accounts: Account[];
}) {
  return (
    <div className="space-y-1.5">
      <Label htmlFor={id}>Счёт-источник</Label>
      <Select value={value} onValueChange={onChange}>
        <SelectTrigger id={id} aria-label="Счёт-источник платежа">
          <SelectValue placeholder="Выберите счёт" />
        </SelectTrigger>
        <SelectContent>
          {accounts.map((item) => (
            <SelectItem key={item.id} value={String(item.id)}>
              {item.name} · {formatMoney(item.balance)} ₽
            </SelectItem>
          ))}
        </SelectContent>
      </Select>
      {accounts.length === 0 && (
        <p className="text-xs text-destructive">
          Нет доступного счёта-источника — создайте обычный счёт (не «Сплит», не «Кредитная
          карта» и не «Кредит»)
        </p>
      )}
    </div>
  );
}

export interface CreditPayDialogProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  /** Счёт-кредит, по которому платим. */
  account: Account;
  /** Строки графика к оплате. */
  paymentIds: number[];
  /** Сумма к оплате по графику — подставляется в поле «Сумма платежа». */
  amount: string;
  /** Проценты в составе платежа по графику — при отклонении не меняются. */
  interest: string;
  /** Дата платежа по графику (для подсказки о досрочности). */
  dueDate?: string | null;
  sourceAccounts: Account[];
  onPaid: () => void | Promise<void>;
}

/**
 * Диалог оплаты строк графика кредита: перевод основного долга на счёт-кредит
 * (source="credit_payment") и расход на проценты (source="credit_interest").
 */
export function CreditPayDialog({
  open,
  onOpenChange,
  account,
  paymentIds,
  amount,
  interest,
  dueDate,
  sourceAccounts,
  onPaid,
}: CreditPayDialogProps) {
  const [fromAccountId, setFromAccountId] = useState("");
  const [paidDate, setPaidDate] = useState(todayIso());
  const [comment, setComment] = useState("");
  const [payAmount, setPayAmount] = useState(amount);
  const [error, setError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    if (!open) return;
    setFromAccountId(defaultSourceId(account, sourceAccounts));
    setPaidDate(todayIso());
    setComment("");
    setPayAmount(amount);
    setError(null);
  }, [open, account, amount, sourceAccounts]);

  const early = dueDate ? paidDate !== "" && paidDate < dueDate.slice(0, 10) : false;
  const plan = Number(amount);
  const interestValue = Number(interest);
  const fact = payAmount.trim() !== "" ? Number(payAmount) : Number.NaN;
  const factFilled = Number.isFinite(fact) && fact > 0;
  const factBelowInterest = factFilled && fact < interestValue;
  const deviation = factFilled ? fact - plan : 0;
  const factPrincipal = factFilled ? fact - interestValue : 0;
  const deviationLabel =
    deviation === 0
      ? "0 ₽"
      : `${deviation > 0 ? "+" : "−"}${formatMoney(Math.abs(deviation))} ₽ в основной долг`;
  const canSubmit =
    paymentIds.length > 0 &&
    fromAccountId !== "" &&
    paidDate !== "" &&
    factFilled &&
    !factBelowInterest;

  const handleSubmit = async (event: FormEvent) => {
    event.preventDefault();
    if (!canSubmit) return;
    setSaving(true);
    setError(null);
    try {
      const result = await api.payCredit(account.id, {
        paymentIds,
        amount: payAmount.trim(),
        fromAccountId: Number(fromAccountId),
        paidDate,
        comment: comment.trim() ? comment.trim() : null,
      });
      const paidMessage = early
        ? "Платёж по кредиту оплачен досрочно"
        : "Платёж по кредиту оплачен";
      const deviationValue = Number(result.deviation);
      const deviationNote =
        deviationValue === 0
          ? ""
          : ` · ${deviationValue > 0 ? "переплата" : "недоплата"} ${formatMoney(
              Math.abs(deviationValue),
            )} ₽ — в основной долг`;
      toast.success(`${paidMessage}${deviationNote}`);
      onOpenChange(false);
      await onPaid();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Не удалось оплатить платёж по кредиту");
    } finally {
      setSaving(false);
    }
  };

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="sm:max-w-md">
        <DialogHeader>
          <DialogTitle>Оплата платежа по кредиту</DialogTitle>
          <DialogDescription>
            {dueDate ? `Платёж на ${formatDayMonth(dueDate)}: ` : "Сумма: "}
            <span className="font-medium text-foreground">{formatMoney(amount)} ₽</span>
          </DialogDescription>
        </DialogHeader>

        <form onSubmit={handleSubmit} className="space-y-4">
          <div className="space-y-1.5">
            <div className="flex items-center justify-between gap-2">
              <Label htmlFor="credit-pay-amount">Сумма платежа, ₽</Label>
              <Button
                type="button"
                variant="link"
                size="sm"
                className="h-auto p-0 text-xs"
                onClick={() => setPayAmount(amount)}
              >
                По графику
              </Button>
            </div>
            <Input
              id="credit-pay-amount"
              required
              type="number"
              step="0.01"
              min="0.01"
              value={payAmount}
              onChange={(e) => setPayAmount(e.target.value)}
            />
            <p className="text-xs text-muted-foreground">
              Проценты в платеже — {formatMoney(interest)} ₽, при отклонении не меняются
            </p>
            {factBelowInterest && (
              <p className="text-xs text-destructive">
                Сумма меньше начисленных процентов — минимум {formatMoney(interest)} ₽
              </p>
            )}
          </div>

          {factFilled && (
            <div className="space-y-1 rounded-lg border bg-muted/30 px-4 py-3 text-sm">
              <div className="flex items-center justify-between gap-2">
                <span className="text-muted-foreground">План</span>
                <span className="tabular-nums">{formatMoney(amount)} ₽</span>
              </div>
              <div className="flex items-center justify-between gap-2">
                <span className="text-muted-foreground">Факт</span>
                <span className="font-medium tabular-nums">{formatMoney(fact)} ₽</span>
              </div>
              <div className="flex items-center justify-between gap-2">
                <span className="text-muted-foreground">Отклонение</span>
                <span
                  className={
                    deviation === 0
                      ? "font-medium tabular-nums"
                      : deviation > 0
                        ? "font-medium tabular-nums text-income"
                        : "font-medium tabular-nums text-expense"
                  }
                >
                  {deviationLabel}
                </span>
              </div>
              {!factBelowInterest && (
                <div className="text-xs text-muted-foreground">
                  Проценты {formatMoney(interest)} ₽ + основной долг{" "}
                  {formatMoney(Math.max(factPrincipal, 0))} ₽
                </div>
              )}
            </div>
          )}

          <SourceAccountField
            id="credit-pay-source"
            value={fromAccountId}
            onChange={setFromAccountId}
            accounts={sourceAccounts}
          />

          <div className="space-y-1.5">
            <Label htmlFor="credit-pay-date">Дата оплаты</Label>
            <Input
              id="credit-pay-date"
              required
              type="date"
              value={paidDate}
              onChange={(e) => setPaidDate(e.target.value)}
            />
            {early && (
              <p className="text-xs text-muted-foreground">
                Дата раньше срока — платёж будет отмечен как досрочный
              </p>
            )}
          </div>

          <div className="space-y-1.5">
            <Label htmlFor="credit-pay-comment">Комментарий</Label>
            <Input
              id="credit-pay-comment"
              maxLength={500}
              placeholder="Необязательно"
              value={comment}
              onChange={(e) => setComment(e.target.value)}
            />
          </div>

          {error && errorBox(error)}

          <DialogFooter>
            <Button type="button" variant="outline" onClick={() => onOpenChange(false)}>
              Отмена
            </Button>
            <Button type="submit" disabled={saving || !canSubmit}>
              {saving
                ? "Оплачиваем…"
                : `Оплатить ${formatMoney(factFilled ? fact : amount)} ₽`}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}

export interface CreditPrepayDialogProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  /** Счёт-кредит, по которому вносится досрочное погашение. */
  account: Account;
  /** Остаток основного долга — подставляется в сумму по умолчанию. */
  remaining: string;
  sourceAccounts: Account[];
  onPrepaid: () => void | Promise<void>;
}

/**
 * Диалог досрочного погашения кредита суммой: перевод на основной долг и
 * пересчёт неоплаченных строк графика (даты сохраняются). Сокращение срока
 * (strategy="term") backend пока не поддерживает — пункт заблокирован.
 */
export function CreditPrepayDialog({
  open,
  onOpenChange,
  account,
  remaining,
  sourceAccounts,
  onPrepaid,
}: CreditPrepayDialogProps) {
  const [amount, setAmount] = useState("");
  const [strategy, setStrategy] = useState<CreditPrepayStrategy>("payment");
  const [fromAccountId, setFromAccountId] = useState("");
  const [paidDate, setPaidDate] = useState(todayIso());
  const [comment, setComment] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    if (!open) return;
    setAmount(String(Number(remaining)));
    setStrategy("payment");
    setFromAccountId(defaultSourceId(account, sourceAccounts));
    setPaidDate(todayIso());
    setComment("");
    setError(null);
  }, [open, account, remaining, sourceAccounts]);

  const canSubmit = fromAccountId !== "" && paidDate !== "" && Number(amount) > 0;

  const handleSubmit = async (event: FormEvent) => {
    event.preventDefault();
    if (!canSubmit) return;
    setSaving(true);
    setError(null);
    try {
      await api.prepayCredit(account.id, {
        amount,
        strategy,
        fromAccountId: Number(fromAccountId),
        paidDate,
        comment: comment.trim() ? comment.trim() : null,
      });
      toast.success("Досрочное погашение проведено");
      onOpenChange(false);
      await onPrepaid();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Не удалось провести погашение");
    } finally {
      setSaving(false);
    }
  };

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="max-h-[90vh] overflow-y-auto sm:max-w-md">
        <DialogHeader>
          <DialogTitle>Досрочное погашение кредита</DialogTitle>
          <DialogDescription>
            Кредит «{account.name}» · остаток основного долга{" "}
            <span className="font-medium text-foreground">{formatMoney(remaining)} ₽</span>
          </DialogDescription>
        </DialogHeader>

        <form onSubmit={handleSubmit} className="space-y-4">
          <div className="space-y-1.5">
            <div className="flex items-center justify-between gap-2">
              <Label htmlFor="credit-prepay-amount">Сумма платежа, ₽</Label>
              <Button
                type="button"
                variant="link"
                size="sm"
                className="h-auto p-0 text-xs"
                onClick={() => setAmount(String(Number(remaining)))}
              >
                Весь остаток
              </Button>
            </div>
            <Input
              id="credit-prepay-amount"
              required
              type="number"
              step="0.01"
              min="0.01"
              value={amount}
              onChange={(e) => setAmount(e.target.value)}
            />
            <p className="text-xs text-muted-foreground">
              Проценты по уже оплаченным платежам не пересчитываются
            </p>
          </div>

          <div className="space-y-1.5">
            <Label htmlFor="credit-prepay-strategy">Как учесть сумму</Label>
            <Select
              value={strategy}
              onValueChange={(value) => setStrategy(value as CreditPrepayStrategy)}
            >
              <SelectTrigger id="credit-prepay-strategy" aria-label="Стратегия досрочного погашения">
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                <SelectItem value="payment">Уменьшить будущий платёж</SelectItem>
                <SelectItem value="term" disabled>
                  Сократить срок (пока не поддерживается)
                </SelectItem>
              </SelectContent>
            </Select>
            <p className="text-xs text-muted-foreground">
              Сумма уменьшит остаток и пересчитает неоплаченные платежи — даты графика
              сохранятся
            </p>
          </div>

          <SourceAccountField
            id="credit-prepay-source"
            value={fromAccountId}
            onChange={setFromAccountId}
            accounts={sourceAccounts}
          />

          <div className="space-y-1.5">
            <Label htmlFor="credit-prepay-date">Дата платежа</Label>
            <Input
              id="credit-prepay-date"
              required
              type="date"
              value={paidDate}
              onChange={(e) => setPaidDate(e.target.value)}
            />
          </div>

          <div className="space-y-1.5">
            <Label htmlFor="credit-prepay-comment">Комментарий</Label>
            <Input
              id="credit-prepay-comment"
              maxLength={500}
              placeholder="Необязательно"
              value={comment}
              onChange={(e) => setComment(e.target.value)}
            />
          </div>

          {error && errorBox(error)}

          <DialogFooter>
            <Button type="button" variant="outline" onClick={() => onOpenChange(false)}>
              Отмена
            </Button>
            <Button type="submit" disabled={saving || !canSubmit}>
              {saving ? "Проводим…" : "Погасить досрочно"}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}

export interface CreditPanelProps {
  /** Счёт-кредит (сумма/остаток/выплачено уже посчитаны backend-ом). */
  account: Account;
  /** Активные счета-источники платежей (не сплит, не кредитная карта, не кредит). */
  sourceAccounts: Account[];
  /** Вызывается после изменения данных кредита (обновить счёт в родителе). */
  onChanged?: () => void | Promise<void>;
}

interface PayTarget {
  paymentIds: number[];
  amount: string;
  interest: string;
  dueDate: string;
}

/**
 * Блок счёта-кредита на странице деталей: «Условия кредита» (сумма, ставка,
 * срок, тип, дата платежа, прогресс), «График платежей» (дата, платёж, основной
 * долг, проценты, остаток, статус), «Операции по кредиту» и диалоги
 * оплаты/досрочного погашения.
 */
export function CreditPanel({ account, sourceAccounts, onChanged }: CreditPanelProps) {
  const [detail, setDetail] = useState<CreditDetail | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [payTarget, setPayTarget] = useState<PayTarget | null>(null);
  const [prepayOpen, setPrepayOpen] = useState(false);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      setDetail(await api.getCreditDetail(account.id));
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Не удалось загрузить кредит");
    } finally {
      setLoading(false);
    }
  }, [account.id]);

  useEffect(() => {
    void load();
  }, [load]);

  const refresh = useCallback(async () => {
    await load();
    await onChanged?.();
  }, [load, onChanged]);

  const schedule = detail?.schedule ?? [];
  const pending = useMemo<CreditPayment[]>(
    () => schedule.filter((item) => item.status !== "paid"),
    [schedule],
  );
  const pendingPrincipal = useMemo(
    () => pending.reduce((sum, item) => sum + Number(item.principal), 0),
    [pending],
  );
  const remaining = pending.length > 0 ? pendingPrincipal : Number(account.debt ?? 0);
  const operations = detail?.operations ?? [];
  const progress = Math.min(100, Math.max(0, account.progress ?? 0));
  const paidPayments = account.paymentsPaid ?? 0;
  const totalPayments = account.paymentsTotal ?? 0;
  const debt = Number(account.debt ?? 0);

  return (
    <div className="space-y-4">
      {error && errorBox(error)}

      <Card>
        <CardHeader className="flex flex-row flex-wrap items-start justify-between gap-3">
          <div className="space-y-1">
            <CardTitle className="flex items-center gap-2">
              <Landmark size={16} />
              Условия кредита
            </CardTitle>
            <CardDescription>
              Платёж = основной долг + проценты на остаток; график пересобирается после досрочки
            </CardDescription>
          </div>
          <Button
            type="button"
            variant="outline"
            size="sm"
            disabled={debt <= 0}
            title={debt <= 0 ? "Кредит погашен" : undefined}
            onClick={() => setPrepayOpen(true)}
          >
            Досрочно
          </Button>
        </CardHeader>
        <CardContent className="space-y-4">
          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
            <div>
              <div className="text-xs text-muted-foreground">Сумма кредита</div>
              <div className="font-medium tabular-nums">
                {formatMoney(account.creditLimit ?? "0")} ₽
              </div>
            </div>
            <div>
              <div className="text-xs text-muted-foreground">Ставка</div>
              <div className="font-medium tabular-nums">
                {Number(account.interestRate ?? 0)}% годовых
              </div>
            </div>
            <div>
              <div className="text-xs text-muted-foreground">Срок</div>
              <div className="font-medium tabular-nums">{account.termMonths ?? "—"} мес</div>
            </div>
            <div>
              <div className="text-xs text-muted-foreground">Тип платежей</div>
              <div className="font-medium">
                {account.paymentType
                  ? (PAYMENT_TYPE_LABEL[account.paymentType] ?? account.paymentType)
                  : "—"}
              </div>
            </div>
            <div>
              <div className="text-xs text-muted-foreground">Первый платёж</div>
              <div className="font-medium">
                {account.firstPaymentDate ? formatDayMonth(account.firstPaymentDate) : "—"}
              </div>
            </div>
            <div>
              <div className="text-xs text-muted-foreground">
                {account.paymentType === "differentiated" ? "Первый платёж (сумма)" : "Платёж в месяц"}
              </div>
              <div className="font-medium tabular-nums">
                {formatMoney(account.monthlyPayment ?? "0")} ₽
              </div>
            </div>
          </div>

          <div className="space-y-1.5">
            <div className="flex items-center justify-between text-sm">
              <span className="text-muted-foreground">Погашено основного долга</span>
              <span className="font-medium tabular-nums">{progress.toFixed(0)}%</span>
            </div>
            <Progress value={progress} aria-label="Прогресс погашения кредита" />
            <div className="flex flex-wrap items-center justify-between gap-2 text-xs text-muted-foreground">
              <span>
                Выплачено{" "}
                <span className="font-medium tabular-nums text-foreground">
                  {formatMoney(account.paidAmount ?? "0")} ₽
                </span>{" "}
                · {paidPayments}/{totalPayments} платежей
              </span>
              <span className="tabular-nums">
                Остаток долга{" "}
                <span className="font-medium text-foreground">{formatMoney(account.debt ?? "0")} ₽</span>
              </span>
            </div>
          </div>

          {account.nearestPaymentDate && (
            <div className="flex flex-wrap items-center justify-between gap-2 rounded-lg border bg-muted/30 px-4 py-3 text-sm">
              <span className="flex items-center gap-2">
                <CalendarClock size={16} className="text-muted-foreground" aria-hidden="true" />
                Ближайший платёж:{" "}
                <span className="font-medium">{formatDayMonth(account.nearestPaymentDate)}</span>
              </span>
              <span className="font-medium tabular-nums">
                {formatMoney(account.nearestPaymentAmount ?? "0")} ₽
              </span>
            </div>
          )}
        </CardContent>
      </Card>

      <Card>
        <CardHeader className="flex flex-row flex-wrap items-start justify-between gap-3">
          <div className="space-y-1">
            <CardTitle>График платежей</CardTitle>
            <CardDescription>
              Платёж = основной долг + проценты; остаток — после платежа
            </CardDescription>
          </div>
          {debt > 0 && (
            <Badge variant="secondary" className="whitespace-nowrap tabular-nums">
              Осталось {formatMoney(account.debt ?? "0")} ₽
            </Badge>
          )}
        </CardHeader>
        <CardContent>
          {loading && schedule.length === 0 ? (
            <p className="text-sm text-muted-foreground">Загрузка…</p>
          ) : schedule.length === 0 ? (
            <p className="text-sm text-muted-foreground">График платежей пока не построен.</p>
          ) : (
            <div className="overflow-x-auto">
              <div className="min-w-[640px] overflow-hidden rounded-lg border">
                <div className="grid grid-cols-[8.5rem_1fr_1fr_1fr_1fr_5.5rem] items-center gap-2 bg-muted/40 px-3 py-2 text-xs font-medium text-muted-foreground">
                  <span>Дата</span>
                  <span className="text-right">Платёж</span>
                  <span className="text-right">Осн. долг</span>
                  <span className="text-right">Проценты</span>
                  <span className="text-right">Остаток</span>
                  <span />
                </div>
                {schedule.map((payment) => (
                  <div
                    key={payment.id}
                    className="grid grid-cols-[8.5rem_1fr_1fr_1fr_1fr_5.5rem] items-center gap-2 border-t px-3 py-2 text-sm"
                  >
                    <div className="space-y-0.5">
                      <div
                        className={
                          payment.status === "paid"
                            ? "text-muted-foreground line-through"
                            : undefined
                        }
                      >
                        {formatDayMonth(payment.dueDate)}
                      </div>
                      <div className="flex flex-wrap gap-1">
                        {payment.status === "paid" && (
                          <Badge variant="secondary" className="text-xs">
                            {payment.paidKind === "early" ? "Досрочно" : "Оплачен"}
                          </Badge>
                        )}
                        {payment.status === "overdue" && (
                          <Badge variant="destructive" className="text-xs">
                            Просрочен
                          </Badge>
                        )}
                      </div>
                    </div>
                    <span className="text-right font-medium tabular-nums">
                      {formatMoney(payment.paidAmount ?? payment.amount)} ₽
                    </span>
                    <span className="text-right tabular-nums text-muted-foreground">
                      {formatMoney(payment.principal)} ₽
                    </span>
                    <span className="text-right tabular-nums text-muted-foreground">
                      {formatMoney(payment.interest)} ₽
                    </span>
                    <span className="text-right tabular-nums text-muted-foreground">
                      {formatMoney(payment.balanceAfter)} ₽
                    </span>
                    <div className="text-right">
                      {payment.status !== "paid" && (
                        <Button
                          type="button"
                          variant="outline"
                          size="sm"
                          onClick={() =>
                            setPayTarget({
                              paymentIds: [payment.id],
                              amount: payment.amount,
                              interest: payment.interest,
                              dueDate: payment.dueDate,
                            })
                          }
                        >
                          Оплатить
                        </Button>
                      )}
                    </div>
                  </div>
                ))}
              </div>
            </div>
          )}
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle>Операции по кредиту</CardTitle>
          <CardDescription>Выдача кредита, платежи в счёт основного долга и проценты</CardDescription>
        </CardHeader>
        <CardContent>
          {loading && operations.length === 0 ? (
            <p className="text-sm text-muted-foreground">Загрузка…</p>
          ) : operations.length === 0 ? (
            <p className="text-sm text-muted-foreground">Операций по кредиту пока нет.</p>
          ) : (
            <div className="divide-y">
              {operations.map((operation) => {
                const isIncome = operation.kind === "income";
                const isTransfer = operation.kind === "transfer";
                return (
                  <div
                    key={operation.id}
                    className="flex flex-wrap items-center justify-between gap-2 py-2.5"
                  >
                    <div className="min-w-0">
                      <div className="flex items-center gap-2">
                        <span className="truncate text-sm font-medium">
                          {CREDIT_OPERATION_LABEL[operation.source] ?? "Операция"}
                        </span>
                        <Badge variant="secondary" className="text-xs">
                          {isIncome ? "Зачисление" : isTransfer ? "Перевод" : "Списание"}
                        </Badge>
                      </div>
                      <div className="truncate text-xs text-muted-foreground">
                        {formatDayMonth(operation.occurredAt)}
                        {operation.comment ? ` · ${operation.comment}` : ""}
                      </div>
                    </div>
                    <span
                      className={
                        isTransfer
                          ? "shrink-0 font-medium tabular-nums text-muted-foreground"
                          : isIncome
                            ? "shrink-0 font-medium tabular-nums text-income"
                            : "shrink-0 font-medium tabular-nums text-expense"
                      }
                    >
                      {isTransfer ? "" : isIncome ? "+" : "−"}
                      {formatMoney(operation.amount)} ₽
                    </span>
                  </div>
                );
              })}
            </div>
          )}
        </CardContent>
      </Card>

      <CreditPayDialog
        open={payTarget !== null}
        onOpenChange={(next) => {
          if (!next) setPayTarget(null);
        }}
        account={account}
        paymentIds={payTarget?.paymentIds ?? []}
        amount={payTarget?.amount ?? "0"}
        interest={payTarget?.interest ?? "0"}
        dueDate={payTarget?.dueDate ?? null}
        sourceAccounts={sourceAccounts}
        onPaid={refresh}
      />
      <CreditPrepayDialog
        open={prepayOpen}
        onOpenChange={setPrepayOpen}
        account={account}
        remaining={String(remaining)}
        sourceAccounts={sourceAccounts}
        onPrepaid={refresh}
      />
    </div>
  );
}

export default CreditPanel;
