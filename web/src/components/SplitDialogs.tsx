import { useEffect, useState } from "react";
import type { FormEvent } from "react";
import { toast } from "sonner";
import * as api from "../api/accounting";
import type { Account, SplitPurchase, SplitStrategy } from "../api/accounting";
import { ApiError } from "../api/client";
import { Button } from "@/components/ui/button";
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
import { formatDayMonth, formatMoney, todayIso } from "../utils/format";

/** Счёт-источник по умолчанию: paymentAccountId сплит-счёта или первый доступный. */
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
          Нет доступного счёта-источника — создайте обычный счёт (не «Сплит»)
        </p>
      )}
    </div>
  );
}

export interface SplitPayDialogProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  /** Сплит-счёт, по которому платим. */
  account: Account;
  /** Строки графика к оплате (одна покупка). */
  paymentIds: number[];
  /** Сумма к оплате по графику — подставляется в поле «Сумма платежа». */
  amount: string;
  /** Остаток по покупке: больше него внести нельзя. */
  remaining?: string | null;
  /** Дата платежа по графику (для подсказки о досрочности). */
  dueDate?: string | null;
  sourceAccounts: Account[];
  onPaid: () => void | Promise<void>;
}

/**
 * Диалог платежа по строкам графика: создаёт перевод «счёт-источник → сплит-счёт»
 * и помечает строки оплаченными (даты графика не меняются). Можно ввести сумму
 * больше или меньше графика — отклонение уходит в хвост графика (как в кредите).
 */
export function SplitPayDialog({
  open,
  onOpenChange,
  account,
  paymentIds,
  amount,
  remaining,
  dueDate,
  sourceAccounts,
  onPaid,
}: SplitPayDialogProps) {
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
  const fact = payAmount.trim() !== "" ? Number(payAmount) : Number.NaN;
  const factFilled = Number.isFinite(fact) && fact > 0;
  const deviation = factFilled ? fact - plan : 0;
  const overRemaining = factFilled && remaining != null && fact > Number(remaining);
  const deviationLabel =
    deviation === 0
      ? "0 ₽"
      : `${deviation > 0 ? "+" : "−"}${formatMoney(Math.abs(deviation))} ₽`;
  const deviationHint =
    deviation > 0
      ? "Переплата уменьшит будущие платежи с конца графика"
      : "Недоплата увеличит последний платёж графика";
  const canSubmit =
    paymentIds.length > 0 &&
    fromAccountId !== "" &&
    paidDate !== "" &&
    factFilled &&
    !overRemaining;

  const handleSubmit = async (event: FormEvent) => {
    event.preventDefault();
    if (!canSubmit) return;
    setSaving(true);
    setError(null);
    try {
      const result = await api.paySplitPayments({
        paymentIds,
        amount: payAmount.trim(),
        fromAccountId: Number(fromAccountId),
        paidDate,
        comment: comment.trim() ? comment.trim() : null,
      });
      const paidMessage = early ? "Платёж оплачен досрочно" : "Платёж оплачен";
      const deviationValue = Number(result.deviation ?? "0");
      const deviationNote =
        deviationValue === 0
          ? ""
          : ` · ${deviationValue > 0 ? "переплата" : "недоплата"} ${formatMoney(
              Math.abs(deviationValue),
            )} ₽ — ${deviationValue > 0 ? "в счёт будущих платежей" : "в последний платёж"}`;
      toast.success(`${paidMessage}${deviationNote}`);
      onOpenChange(false);
      await onPaid();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Не удалось оплатить платёж");
    } finally {
      setSaving(false);
    }
  };

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="sm:max-w-md">
        <DialogHeader>
          <DialogTitle>Оплата платежа по сплиту</DialogTitle>
          <DialogDescription>
            {dueDate ? `Платёж на ${formatDayMonth(dueDate)}: ` : "Сумма: "}
            <span className="font-medium text-foreground">{formatMoney(amount)} ₽</span>
          </DialogDescription>
        </DialogHeader>

        <form onSubmit={handleSubmit} className="space-y-4">
          <div className="space-y-1.5">
            <div className="flex items-center justify-between gap-2">
              <Label htmlFor="split-pay-amount">Сумма платежа, ₽</Label>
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
              id="split-pay-amount"
              required
              type="number"
              step="0.01"
              min="0.01"
              value={payAmount}
              onChange={(e) => setPayAmount(e.target.value)}
            />
            <p className="text-xs text-muted-foreground">
              {remaining != null
                ? `Можно внести больше графика — остаток по покупке ${formatMoney(remaining)} ₽`
                : "Можно внести больше графика — переплата уйдёт в будущие платежи"}
            </p>
            {overRemaining && (
              <p className="text-xs text-destructive">
                Сумма больше остатка по покупке — максимум {formatMoney(remaining ?? "0")} ₽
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
              {deviation !== 0 && (
                <div className="text-xs text-muted-foreground">{deviationHint}</div>
              )}
            </div>
          )}

          <SourceAccountField
            id="split-pay-source"
            value={fromAccountId}
            onChange={setFromAccountId}
            accounts={sourceAccounts}
          />

          <div className="space-y-1.5">
            <Label htmlFor="split-pay-date">Дата оплаты</Label>
            <Input
              id="split-pay-date"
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
            <Label htmlFor="split-pay-comment">Комментарий</Label>
            <Input
              id="split-pay-comment"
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

export interface SplitPrepayDialogProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  /** Сплит-счёт покупки. */
  account: Account;
  /** Покупка, по которой вносится досрочное погашение. */
  purchase: SplitPurchase | null;
  sourceAccounts: Account[];
  onPrepaid: () => void | Promise<void>;
}

/**
 * Диалог досрочного погашения покупки: перевод на сплит-счёт и либо пересчёт
 * будущих платежей (остаток / кол-во строк, даты сохраняются), либо закрытие
 * ближайших строк. Полная сумма закрывает покупку.
 */
export function SplitPrepayDialog({
  open,
  onOpenChange,
  account,
  purchase,
  sourceAccounts,
  onPrepaid,
}: SplitPrepayDialogProps) {
  const [amount, setAmount] = useState("");
  const [strategy, setStrategy] = useState<SplitStrategy>("recalc");
  const [fromAccountId, setFromAccountId] = useState("");
  const [paidDate, setPaidDate] = useState(todayIso());
  const [comment, setComment] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);

  const remaining = purchase ? Number(purchase.remainingAmount) : 0;

  useEffect(() => {
    if (!open || !purchase) return;
    setAmount(String(Number(purchase.remainingAmount)));
    setStrategy("recalc");
    setFromAccountId(defaultSourceId(account, sourceAccounts));
    setPaidDate(todayIso());
    setComment("");
    setError(null);
  }, [open, account, purchase, sourceAccounts]);

  const canSubmit =
    purchase !== null &&
    fromAccountId !== "" &&
    paidDate !== "" &&
    Number(amount) > 0;

  const handleSubmit = async (event: FormEvent) => {
    event.preventDefault();
    if (!canSubmit || !purchase) return;
    setSaving(true);
    setError(null);
    try {
      await api.prepaySplitPurchase(purchase.id, {
        amount,
        strategy,
        fromAccountId: Number(fromAccountId),
        date: paidDate,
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
          <DialogTitle>Досрочное погашение</DialogTitle>
          <DialogDescription>
            {purchase
              ? `Покупка ${formatDayMonth(purchase.purchaseDate)} на ${formatMoney(
                  purchase.amount,
                )} ₽ · осталось ${formatMoney(purchase.remainingAmount)} ₽`
              : "Покупка не выбрана"}
          </DialogDescription>
        </DialogHeader>

        <form onSubmit={handleSubmit} className="space-y-4">
          <div className="space-y-1.5">
            <div className="flex items-center justify-between gap-2">
              <Label htmlFor="split-prepay-amount">Сумма платежа, ₽</Label>
              <Button
                type="button"
                variant="link"
                size="sm"
                className="h-auto p-0 text-xs"
                onClick={() => setAmount(String(remaining))}
              >
                Весь остаток
              </Button>
            </div>
            <Input
              id="split-prepay-amount"
              required
              type="number"
              step="0.01"
              min="0.01"
              value={amount}
              onChange={(e) => setAmount(e.target.value)}
            />
          </div>

          <div className="space-y-1.5">
            <Label htmlFor="split-prepay-strategy">Как учесть сумму</Label>
            <Select
              value={strategy}
              onValueChange={(value) => setStrategy(value as SplitStrategy)}
            >
              <SelectTrigger id="split-prepay-strategy" aria-label="Стратегия досрочного погашения">
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                <SelectItem value="recalc">Пересчитать будущие платежи</SelectItem>
                <SelectItem value="credit_next">Закрыть ближайшие платежи</SelectItem>
              </SelectContent>
            </Select>
            <p className="text-xs text-muted-foreground">
              {strategy === "recalc"
                ? "Остаток делится заново между будущими платежами, даты сохраняются"
                : "Сумма должна точно совпадать с суммой ближайших платежей графика"}
            </p>
          </div>

          <SourceAccountField
            id="split-prepay-source"
            value={fromAccountId}
            onChange={setFromAccountId}
            accounts={sourceAccounts}
          />

          <div className="space-y-1.5">
            <Label htmlFor="split-prepay-date">Дата платежа</Label>
            <Input
              id="split-prepay-date"
              required
              type="date"
              value={paidDate}
              onChange={(e) => setPaidDate(e.target.value)}
            />
          </div>

          <div className="space-y-1.5">
            <Label htmlFor="split-prepay-comment">Комментарий</Label>
            <Input
              id="split-prepay-comment"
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
