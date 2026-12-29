import { Split } from "lucide-react";
import { useEffect, useState } from "react";
import type { FormEvent } from "react";
import { toast } from "sonner";
import * as api from "../api/accounting";
import type { Account, Category, SplitFrequency, SplitPreview } from "../api/accounting";
import { ApiError } from "../api/client";
import { CategoryIcon } from "./CategoryIcon";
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

/** Допустимые сроки сплита, мес. */
export const SPLIT_TERMS: number[] = [2, 4, 6, 12, 24];
/** Раз в две недели доступно только для срока 2 месяца. */
const BIWEEKLY_TERM = 2;
const DEFAULT_TERM = 4;
/** Сколько строк графика показываем до сворачивания. */
const SCHEDULE_PREVIEW_LIMIT = 6;

export interface SplitPurchaseDialogProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  /** Сплит-счёт, на который оформляется покупка. */
  account: Account;
  /** Категории расходов (активные) для выбора категории покупки. */
  categories: Category[];
  /** Вызывается после успешного создания покупки (обновить данные). */
  onCreated: () => void | Promise<void>;
}

/**
 * Диалог «Новая покупка в сплит»: сумма, категория, срок, частота и дата
 * первого платежа с предпросмотром графика (равные платежи, переплата 0).
 */
export function SplitPurchaseDialog({
  open,
  onOpenChange,
  account,
  categories,
  onCreated,
}: SplitPurchaseDialogProps) {
  const [amount, setAmount] = useState("");
  const [categoryId, setCategoryId] = useState("");
  const [purchaseDate, setPurchaseDate] = useState(todayIso());
  const [termMonths, setTermMonths] = useState(DEFAULT_TERM);
  const [frequency, setFrequency] = useState<SplitFrequency>("monthly");
  const [firstPaymentDate, setFirstPaymentDate] = useState("");
  const [comment, setComment] = useState("");
  const [preview, setPreview] = useState<SplitPreview | null>(null);
  const [previewError, setPreviewError] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);

  // Сброс формы при каждом открытии.
  useEffect(() => {
    if (!open) return;
    setAmount("");
    setCategoryId("");
    setPurchaseDate(todayIso());
    setTermMonths(DEFAULT_TERM);
    setFrequency("monthly");
    setFirstPaymentDate("");
    setComment("");
    setPreview(null);
    setPreviewError(null);
    setError(null);
  }, [open]);

  // Частота «раз в две недели» есть только у срока 2 месяца.
  useEffect(() => {
    if (termMonths !== BIWEEKLY_TERM && frequency === "biweekly") {
      setFrequency("monthly");
    }
  }, [termMonths, frequency]);

  // Предпросмотр графика (с дебаунсом, чтобы не дёргать API на каждый символ).
  useEffect(() => {
    if (!open) return;
    const value = Number(amount);
    if (!Number.isFinite(value) || value <= 0) {
      setPreview(null);
      setPreviewError(null);
      return;
    }
    let cancelled = false;
    const timer = window.setTimeout(() => {
      api
        .previewSplit({
          amount,
          termMonths,
          frequency,
          purchaseDate: purchaseDate || undefined,
          firstPaymentDate: firstPaymentDate || null,
        })
        .then((data) => {
          if (cancelled) return;
          setPreview(data);
          setPreviewError(null);
        })
        .catch((err) => {
          if (cancelled) return;
          setPreview(null);
          setPreviewError(
            err instanceof ApiError ? err.message : "Не удалось построить график",
          );
        });
    }, 250);
    return () => {
      cancelled = true;
      window.clearTimeout(timer);
    };
  }, [open, amount, termMonths, frequency, purchaseDate, firstPaymentDate]);

  const available = Number(account.available ?? 0);
  const biweeklyAvailable = termMonths === BIWEEKLY_TERM;

  const handleSubmit = async (event: FormEvent) => {
    event.preventDefault();
    const value = Number(amount);
    if (!Number.isFinite(value) || value <= 0) {
      setError("Сумма должна быть больше нуля");
      return;
    }
    if (!categoryId) {
      setError("Выберите категорию");
      return;
    }
    setSaving(true);
    setError(null);
    try {
      await api.createSplitPurchase({
        accountId: account.id,
        categoryId: Number(categoryId),
        amount,
        purchaseDate,
        termMonths,
        frequency,
        firstPaymentDate: firstPaymentDate || null,
        comment: comment.trim() ? comment.trim() : null,
      });
      toast.success("Покупка в сплит оформлена");
      onOpenChange(false);
      await onCreated();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Не удалось оформить покупку");
    } finally {
      setSaving(false);
    }
  };

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="max-h-[90vh] overflow-y-auto sm:max-w-xl">
        <DialogHeader>
          <DialogTitle>Новая покупка в сплит</DialogTitle>
          <DialogDescription>
            Расход на сумму покупки и график равных платежей. Доступно: {formatMoney(available)}{" "}
            ₽
          </DialogDescription>
        </DialogHeader>

        <form onSubmit={handleSubmit} className="space-y-4">
          <div className="grid gap-4 sm:grid-cols-2">
            <div className="space-y-1.5">
              <Label htmlFor="split-purchase-amount">Сумма покупки, ₽</Label>
              <Input
                id="split-purchase-amount"
                required
                type="number"
                step="0.01"
                min="0.01"
                placeholder="10000"
                value={amount}
                onChange={(e) => setAmount(e.target.value)}
              />
            </div>

            <div className="space-y-1.5">
              <Label htmlFor="split-purchase-category">Категория</Label>
              <Select value={categoryId} onValueChange={setCategoryId}>
                <SelectTrigger id="split-purchase-category" aria-label="Категория покупки">
                  <SelectValue placeholder="Выберите категорию" />
                </SelectTrigger>
                <SelectContent>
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
          </div>

          <div className="grid gap-4 sm:grid-cols-2">
            <div className="space-y-1.5">
              <Label htmlFor="split-purchase-date">Дата покупки</Label>
              <Input
                id="split-purchase-date"
                required
                type="date"
                value={purchaseDate}
                onChange={(e) => setPurchaseDate(e.target.value)}
              />
            </div>

            <div className="space-y-1.5">
              <Label htmlFor="split-purchase-term">Срок, мес</Label>
              <Select
                value={String(termMonths)}
                onValueChange={(value) => setTermMonths(Number(value))}
              >
                <SelectTrigger id="split-purchase-term" aria-label="Срок сплита">
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  {SPLIT_TERMS.map((term) => (
                    <SelectItem key={term} value={String(term)}>
                      {term} мес
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </div>
          </div>

          <div className="grid gap-4 sm:grid-cols-2">
            <div className="space-y-1.5">
              <Label htmlFor="split-purchase-frequency">Частота платежей</Label>
              <Select
                value={frequency}
                onValueChange={(value) => setFrequency(value as SplitFrequency)}
              >
                <SelectTrigger id="split-purchase-frequency" aria-label="Частота платежей">
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  <SelectItem value="monthly">Раз в месяц (1-е число)</SelectItem>
                  <SelectItem value="biweekly" disabled={!biweeklyAvailable}>
                    Раз в две недели (1 и 16)
                  </SelectItem>
                </SelectContent>
              </Select>
              <p className="text-xs text-muted-foreground">
                {biweeklyAvailable
                  ? "Раз в две недели доступно только для срока 2 месяца"
                  : "Для срока больше 2 месяцев — только раз в месяц"}
              </p>
            </div>

            <div className="space-y-1.5">
              <Label htmlFor="split-purchase-first">Первый платёж</Label>
              <Input
                id="split-purchase-first"
                type="date"
                value={firstPaymentDate}
                onChange={(e) => setFirstPaymentDate(e.target.value)}
              />
              <p className="text-xs text-muted-foreground">
                {preview
                  ? `График начнётся ${formatDayMonth(preview.firstPaymentDate)}`
                  : "Если пусто — ближайшая платёжная дата после покупки"}
              </p>
            </div>
          </div>

          <div className="space-y-1.5">
            <Label htmlFor="split-purchase-comment">Комментарий</Label>
            <Input
              id="split-purchase-comment"
              maxLength={500}
              placeholder="Необязательно"
              value={comment}
              onChange={(e) => setComment(e.target.value)}
            />
          </div>

          {previewError && (
            <div
              role="alert"
              className="rounded-lg border border-destructive/40 bg-destructive/10 px-4 py-3 text-sm text-destructive"
            >
              {previewError}
            </div>
          )}

          {preview && (
            <div className="space-y-3 rounded-lg border bg-muted/30 p-4">
              <div className="flex items-center gap-2">
                <span
                  className="flex h-7 w-7 items-center justify-center rounded-md bg-primary/10 text-primary"
                  aria-hidden="true"
                >
                  <Split size={15} />
                </span>
                <div className="space-y-0.5">
                  <div className="text-sm font-medium">График платежей</div>
                  <div className="text-xs text-muted-foreground">
                    Первый платёж {formatDayMonth(preview.firstPaymentDate)} ·{" "}
                    {preview.paymentsCount} платежей
                  </div>
                </div>
              </div>

              <div className="grid gap-3 sm:grid-cols-3">
                <div className="space-y-0.5">
                  <div className="text-xs text-muted-foreground">Платёж</div>
                  <div className="font-medium tabular-nums">
                    {formatMoney(preview.paymentAmount)} ₽
                  </div>
                </div>
                <div className="space-y-0.5">
                  <div className="text-xs text-muted-foreground">Всего к оплате</div>
                  <div className="font-medium tabular-nums">{formatMoney(preview.total)} ₽</div>
                </div>
                <div className="space-y-0.5">
                  <div className="text-xs text-muted-foreground">Переплата</div>
                  <div className="font-medium tabular-nums">{formatMoney(preview.overpay)} ₽</div>
                </div>
              </div>

              <div className="space-y-1 border-t pt-3">
                {preview.schedule.slice(0, SCHEDULE_PREVIEW_LIMIT).map((item) => (
                  <div
                    key={item.dueDate}
                    className="flex items-center justify-between text-sm"
                  >
                    <span className="text-muted-foreground">{formatDayMonth(item.dueDate)}</span>
                    <span className="font-medium tabular-nums">{formatMoney(item.amount)} ₽</span>
                  </div>
                ))}
                {preview.schedule.length > SCHEDULE_PREVIEW_LIMIT && (
                  <div className="pt-1 text-xs text-muted-foreground">
                    … ещё {preview.schedule.length - SCHEDULE_PREVIEW_LIMIT} платежей
                  </div>
                )}
              </div>
            </div>
          )}

          {error && (
            <div
              role="alert"
              className="rounded-lg border border-destructive/40 bg-destructive/10 px-4 py-3 text-sm text-destructive"
            >
              {error}
            </div>
          )}

          <DialogFooter>
            <Button type="button" variant="outline" onClick={() => onOpenChange(false)}>
              Отмена
            </Button>
            <Button type="submit" disabled={saving}>
              {saving ? "Оформляем…" : "Оформить покупку"}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}

export default SplitPurchaseDialog;
