import { Plus, Split, Trash2 } from "lucide-react";
import { useCallback, useEffect, useMemo, useState } from "react";
import { toast } from "sonner";
import * as api from "../api/accounting";
import type { Account, Category, SplitPurchase, SplitUpcoming } from "../api/accounting";
import { ApiError } from "../api/client";
import { SplitPrepayDialog, SplitPayDialog } from "./SplitDialogs";
import { SPLIT_TERMS, SplitPurchaseDialog } from "./SplitPurchaseDialog";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { Progress } from "@/components/ui/progress";
import { formatDayMonth, formatMoney } from "../utils/format";

/** Сколько платежей покупки показываем до «Показать все». */
const PAYMENTS_PREVIEW_LIMIT = 3;

const FREQUENCY_LABEL: Record<string, string> = {
  monthly: "раз в месяц",
  biweekly: "раз в 2 недели",
};

function frequencyLabel(frequency: string): string {
  return FREQUENCY_LABEL[frequency] ?? frequency;
}

/** Платёж «N платежей» в правильной форме. */
function paymentsWord(count: number): string {
  const mod10 = count % 10;
  const mod100 = count % 100;
  if (mod10 === 1 && mod100 !== 11) return "платёж";
  if (mod10 >= 2 && mod10 <= 4 && (mod100 < 12 || mod100 > 14)) return "платежа";
  return "платежей";
}

export interface SplitAccountPanelProps {
  /** Сплит-счёт (лимит/долг/доступно уже посчитаны backend-ом). */
  account: Account;
  /** Активные счета, не являющиеся сплитом (источники платежей). */
  sourceAccounts: Account[];
  /** Активные категории расходов для выбора категории покупки. */
  categories: Category[];
  /** Вызывается после изменения данных сплита (обновить счёт в родителе). */
  onChanged?: () => void | Promise<void>;
}

interface PayTarget {
  paymentIds: number[];
  amount: string;
  dueDate: string;
  /** Остаток по покупке: больше него внести нельзя. */
  remaining: string | null;
}

/**
 * Блок сплит-счёта на странице деталей: «Условия сплита», «Будущие платежи»
 * (агрегат по датам), «Покупки в сплит» и диалоги покупки/оплаты/досрочки.
 */
export function SplitAccountPanel({
  account,
  sourceAccounts,
  categories,
  onChanged,
}: SplitAccountPanelProps) {
  const [purchases, setPurchases] = useState<SplitPurchase[]>([]);
  const [upcoming, setUpcoming] = useState<SplitUpcoming | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [expanded, setExpanded] = useState<Set<number>>(new Set());
  const [purchaseOpen, setPurchaseOpen] = useState(false);
  const [payTarget, setPayTarget] = useState<PayTarget | null>(null);
  const [prepayPurchase, setPrepayPurchase] = useState<SplitPurchase | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [purchaseList, upcomingData] = await Promise.all([
        api.getSplitPurchases(account.id),
        api.getSplitUpcoming(account.id, 10),
      ]);
      setPurchases(purchaseList);
      setUpcoming(upcomingData);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Не удалось загрузить сплит");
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

  /** pending-строки по датам: какие строки и сколько покупок стоят на дату. */
  const pendingByDate = useMemo(() => {
    const map = new Map<string, { ids: number[]; purchaseIds: Set<number> }>();
    purchases.forEach((purchase) => {
      purchase.payments.forEach((payment) => {
        if (payment.status === "paid") return;
        const entry = map.get(payment.dueDate) ?? { ids: [], purchaseIds: new Set<number>() };
        entry.ids.push(payment.id);
        entry.purchaseIds.add(purchase.id);
        map.set(payment.dueDate, entry);
      });
    });
    return map;
  }, [purchases]);

  const toggleExpanded = (id: number) => {
    setExpanded((prev) => {
      const next = new Set(prev);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      return next;
    });
  };

  const handleDelete = async (purchase: SplitPurchase) => {
    const confirmed = window.confirm(
      `Удалить покупку от ${formatDayMonth(purchase.purchaseDate)} на ${formatMoney(
        purchase.amount,
      )} ₽? Расход и график платежей будут удалены.`,
    );
    if (!confirmed) return;
    try {
      await api.deleteSplitPurchase(purchase.id);
      toast.success("Покупка удалена");
      await refresh();
    } catch (err) {
      toast.error(err instanceof ApiError ? err.message : "Не удалось удалить покупку");
    }
  };

  const debt = Number(account.debt ?? 0);
  const limit = Number(account.creditLimit ?? 0);
  const usedPercent = limit > 0 ? Math.min(100, Math.max(0, (debt / limit) * 100)) : 0;
  const nearestLabel = account.nearestPaymentDate
    ? formatDayMonth(account.nearestPaymentDate)
    : null;
  const upcomingItems = upcoming?.items ?? [];

  return (
    <div className="space-y-4">
      {error && (
        <div
          role="alert"
          className="rounded-lg border border-destructive/40 bg-destructive/10 px-4 py-3 text-sm text-destructive"
        >
          {error}
        </div>
      )}

      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2">
            <Split size={16} />
            Условия сплита
          </CardTitle>
          <CardDescription>
            Равные платежи без процентов в льготный период — переплата 0 ₽
          </CardDescription>
        </CardHeader>
        <CardContent className="space-y-4">
          <div className="space-y-1.5">
            <div className="flex items-center justify-between text-sm">
              <span className="text-muted-foreground">Использовано лимита</span>
              <span className="font-medium tabular-nums">{usedPercent.toFixed(0)}%</span>
            </div>
            <Progress value={usedPercent} aria-label="Использовано лимита" />
            <div className="flex items-center justify-between text-xs text-muted-foreground">
              <span>Долг {formatMoney(debt)} ₽</span>
              <span>Лимит {formatMoney(limit)} ₽</span>
            </div>
          </div>

          {nearestLabel && account.nearestPaymentAmount && (
            <div className="rounded-lg border bg-muted/30 px-4 py-3 text-sm">
              Ближайший платёж: <span className="font-medium">{nearestLabel}</span> —{" "}
              <span className="font-medium tabular-nums">
                {formatMoney(account.nearestPaymentAmount)} ₽
              </span>
            </div>
          )}

          <div className="overflow-hidden rounded-lg border">
            <div className="grid grid-cols-3 gap-2 bg-muted/40 px-4 py-2 text-xs font-medium text-muted-foreground">
              <span>Срок</span>
              <span className="text-right">Платёж</span>
              <span className="text-right">Переплата</span>
            </div>
            {SPLIT_TERMS.map((term) => (
              <div
                key={term}
                className="grid grid-cols-3 gap-2 border-t px-4 py-2 text-sm"
              >
                <span>{term} мес</span>
                <span className="text-right tabular-nums">
                  {debt > 0 ? `${formatMoney(debt / term)} ₽` : "—"}
                </span>
                <span className="text-right tabular-nums text-muted-foreground">0,00 ₽</span>
              </div>
            ))}
          </div>
          <p className="text-xs text-muted-foreground">
            {debt > 0
              ? `Расчёт платежа — для текущего долга ${formatMoney(debt)} ₽.`
              : "Расчёт платежа появится после первой покупки."}{" "}
            Для срока 2 мес доступна частота «раз в 2 недели» (платежи 1 и 16 числа).
          </p>
        </CardContent>
      </Card>

      <Card>
        <CardHeader className="flex flex-row items-start justify-between gap-3">
          <div className="space-y-1">
            <CardTitle>Будущие платежи</CardTitle>
            <CardDescription>Сумма всех неоплаченных платежей по датам</CardDescription>
          </div>
          {upcoming && Number(upcoming.total) > 0 && (
            <Badge variant="secondary" className="whitespace-nowrap tabular-nums">
              Всего {formatMoney(upcoming.total)} ₽
            </Badge>
          )}
        </CardHeader>
        <CardContent>
          {loading && purchases.length === 0 ? (
            <p className="text-sm text-muted-foreground">Загрузка…</p>
          ) : upcomingItems.length === 0 ? (
            <p className="text-sm text-muted-foreground">
              Запланированных платежей нет — долг закрыт.
            </p>
          ) : (
            <div className="divide-y">
              {upcomingItems.map((item) => {
                const detail = pendingByDate.get(item.date);
                const canPay = Boolean(
                  detail && detail.purchaseIds.size === 1 && detail.ids.length > 0,
                );
                const payPurchase = detail
                  ? purchases.find((purchase) => detail.purchaseIds.has(purchase.id))
                  : undefined;
                return (
                  <div
                    key={item.date}
                    className="flex flex-wrap items-center justify-between gap-2 py-2.5"
                  >
                    <div className="flex items-center gap-2">
                      <span className="text-sm font-medium">{formatDayMonth(item.date)}</span>
                      <Badge variant="secondary" className="text-xs tabular-nums">
                        {item.count} {paymentsWord(item.count)}
                      </Badge>
                      {item.isOverdue && <Badge variant="destructive">Просрочен</Badge>}
                    </div>
                    <div className="flex items-center gap-3">
                      <span className="font-medium tabular-nums">
                        {formatMoney(item.amount)} ₽
                      </span>
                      {canPay && detail && (
                        <Button
                          type="button"
                          variant="outline"
                          size="sm"
                          onClick={() =>
                            setPayTarget({
                              paymentIds: detail.ids,
                              amount: item.amount,
                              dueDate: item.date,
                              remaining: payPurchase?.remainingAmount ?? null,
                            })
                          }
                        >
                          Оплатить
                        </Button>
                      )}
                    </div>
                  </div>
                );
              })}
            </div>
          )}
          {upcomingItems.length > 0 &&
            upcomingItems.some(
              (item) => (pendingByDate.get(item.date)?.purchaseIds.size ?? 0) > 1,
            ) && (
              <p className="pt-3 text-xs text-muted-foreground">
                На одну дату приходятся покупки разных сплитов — оплачивайте их по отдельности
                в списке покупок ниже.
              </p>
            )}
        </CardContent>
      </Card>

      <Card>
        <CardHeader className="flex flex-row items-center justify-between gap-3">
          <div className="space-y-1">
            <CardTitle>Покупки в сплит</CardTitle>
            <CardDescription>Расход на дату покупки и график равных платежей</CardDescription>
          </div>
          <Button type="button" size="sm" onClick={() => setPurchaseOpen(true)}>
            <Plus />
            Новая покупка
          </Button>
        </CardHeader>
        <CardContent>
          {loading && purchases.length === 0 ? (
            <p className="text-sm text-muted-foreground">Загрузка…</p>
          ) : purchases.length === 0 ? (
            <p className="text-sm text-muted-foreground">
              Покупок пока нет. Оформите первую — расход добавится на счёт, а платежи
              разложатся по датам.
            </p>
          ) : (
            <div className="space-y-3">
              {purchases.map((purchase) => {
                const isExpanded = expanded.has(purchase.id);
                const unpaid = purchase.payments.filter(
                  (payment) => payment.status !== "paid",
                );
                const visiblePayments = isExpanded
                  ? purchase.payments
                  : unpaid.slice(0, PAYMENTS_PREVIEW_LIMIT);
                return (
                  <div key={purchase.id} className="rounded-lg border p-4">
                    <div className="flex flex-wrap items-start justify-between gap-2">
                      <div className="space-y-0.5">
                        <div className="flex items-center gap-2">
                          <span className="font-medium tabular-nums">
                            {formatMoney(purchase.amount)} ₽
                          </span>
                          <Badge variant="secondary">
                            {purchase.status === "active" ? "Активна" : "Закрыта"}
                          </Badge>
                        </div>
                        <div className="text-xs text-muted-foreground">
                          {formatDayMonth(purchase.purchaseDate)} · {purchase.termMonths} мес ·{" "}
                          {frequencyLabel(purchase.frequency)} · платёж{" "}
                          {formatMoney(purchase.paymentAmount)} ₽
                        </div>
                      </div>
                      <div className="flex items-center gap-1">
                        {purchase.status === "active" && (
                          <Button
                            type="button"
                            variant="outline"
                            size="sm"
                            onClick={() => setPrepayPurchase(purchase)}
                          >
                            Досрочно
                          </Button>
                        )}
                        <Button
                          type="button"
                          variant="ghost"
                          size="icon"
                          className="text-muted-foreground hover:text-destructive"
                          title="Удалить покупку"
                          aria-label="Удалить покупку"
                          onClick={() => void handleDelete(purchase)}
                        >
                          <Trash2 />
                        </Button>
                      </div>
                    </div>

                    <div className="mt-3 space-y-1.5">
                      <Progress value={purchase.progress} aria-label="Прогресс покупки" />
                      <div className="flex flex-wrap items-center justify-between gap-2 text-xs text-muted-foreground">
                        <span>
                          Оплачено {formatMoney(purchase.paidAmount)} ₽ из{" "}
                          {formatMoney(purchase.amount)} ₽ · {purchase.paymentsPaid}/
                          {purchase.paymentsTotal} платежей
                        </span>
                        <span className="tabular-nums">
                          Осталось {formatMoney(purchase.remainingAmount)} ₽
                        </span>
                      </div>
                    </div>

                    {visiblePayments.length > 0 && (
                      <div className="mt-3 divide-y rounded-lg border">
                        {visiblePayments.map((payment) => (
                          <div
                            key={payment.id}
                            className="flex flex-wrap items-center justify-between gap-2 px-3 py-2 text-sm"
                          >
                            <div className="flex items-center gap-2">
                              <span
                                className={
                                  payment.status === "paid"
                                    ? "text-muted-foreground line-through"
                                    : undefined
                                }
                              >
                                {formatDayMonth(payment.dueDate)}
                              </span>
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
                            <div className="flex items-center gap-3">
                              <span className="tabular-nums">
                                {formatMoney(payment.amount)} ₽
                              </span>
                              {payment.status !== "paid" && (
                                <Button
                                  type="button"
                                  variant="outline"
                                  size="sm"
                                  onClick={() =>
                                    setPayTarget({
                                      paymentIds: [payment.id],
                                      amount: payment.amount,
                                      dueDate: payment.dueDate,
                                      remaining: purchase.remainingAmount,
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
                    )}

                    {(isExpanded || purchase.payments.length > visiblePayments.length) && (
                      <Button
                        type="button"
                        variant="link"
                        size="sm"
                        className="mt-2 h-auto p-0 text-xs"
                        onClick={() => toggleExpanded(purchase.id)}
                      >
                        {isExpanded
                          ? "Свернуть"
                          : `Показать все платежи (${purchase.payments.length})`}
                      </Button>
                    )}
                  </div>
                );
              })}
            </div>
          )}
        </CardContent>
      </Card>

      <SplitPurchaseDialog
        open={purchaseOpen}
        onOpenChange={setPurchaseOpen}
        account={account}
        categories={categories}
        onCreated={refresh}
      />
      <SplitPayDialog
        open={payTarget !== null}
        onOpenChange={(next) => {
          if (!next) setPayTarget(null);
        }}
        account={account}
        paymentIds={payTarget?.paymentIds ?? []}
        amount={payTarget?.amount ?? "0"}
        remaining={payTarget?.remaining ?? null}
        dueDate={payTarget?.dueDate ?? null}
        sourceAccounts={sourceAccounts}
        onPaid={refresh}
      />
      <SplitPrepayDialog
        open={prepayPurchase !== null}
        onOpenChange={(next) => {
          if (!next) setPrepayPurchase(null);
        }}
        account={account}
        purchase={prepayPurchase}
        sourceAccounts={sourceAccounts}
        onPrepaid={refresh}
      />
    </div>
  );
}

export default SplitAccountPanel;
