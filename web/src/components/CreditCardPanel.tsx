import { CreditCard, Pencil } from "lucide-react";
import { useCallback, useEffect, useState } from "react";
import { toast } from "sonner";
import * as api from "../api/accounting";
import type {
  Account,
  CreditCardDetail,
  CreditCardStatement,
  CreditCardStatus,
} from "../api/accounting";
import { ApiError } from "../api/client";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Progress } from "@/components/ui/progress";
import { formatDayMonth, formatMoney } from "../utils/format";

/** Статус выписки/траты: подписи и цвета бейджа. */
const STATUS_META: Record<CreditCardStatus, { label: string; className: string }> = {
  paid: { label: "Погашена", className: "bg-income/10 text-income" },
  pending: { label: "Ждёт платежа", className: "bg-muted text-muted-foreground" },
  burned: { label: "Грейс сгорел", className: "bg-destructive/10 text-destructive" },
};

function StatusBadge({ status }: { status: CreditCardStatus }) {
  const meta = STATUS_META[status];
  return (
    <Badge variant="secondary" className={meta.className}>
      {meta.label}
    </Badge>
  );
}

export interface CreditCardPanelProps {
  account: Account;
  /** Колбэк после изменений — перезагрузить счёт и операции на странице. */
  onChanged: () => void | Promise<void>;
}

/**
 * Блок кредитной карты: условия грейса (8–7, выписка 8-е, платёж 1-е),
 * лимит переводов за расчётный месяц (редактируемый), текущая выписка,
 * траты расчётного месяца и история выписок.
 */
export function CreditCardPanel({ account, onChanged }: CreditCardPanelProps) {
  const [detail, setDetail] = useState<CreditCardDetail | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [editingLimit, setEditingLimit] = useState(false);
  const [limitDraft, setLimitDraft] = useState("");
  const [savingLimit, setSavingLimit] = useState(false);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      setDetail(await api.getCreditCardDetail(account.id));
    } catch (err) {
      setError(
        err instanceof ApiError ? err.message : "Не удалось загрузить данные кредитной карты",
      );
    } finally {
      setLoading(false);
    }
  }, [account.id]);

  useEffect(() => {
    void load();
  }, [load]);

  const startEditLimit = () => {
    setLimitDraft(account.transferLimit === null ? "" : String(Number(account.transferLimit)));
    setEditingLimit(true);
  };

  const saveLimit = async () => {
    setSavingLimit(true);
    try {
      const trimmed = limitDraft.trim();
      await api.updateAccount(account.id, {
        transferLimit: trimmed === "" ? null : trimmed,
      });
      toast.success("Лимит переводов обновлён");
      setEditingLimit(false);
      await load();
      await onChanged();
    } catch (err) {
      toast.error(
        err instanceof ApiError ? err.message : "Не удалось обновить лимит переводов",
      );
    } finally {
      setSavingLimit(false);
    }
  };

  const transferProgress = account.transferLimitProgress;
  const transferProgressValue = Math.min(100, Math.max(0, transferProgress ?? 0));
  const hasTransferLimit = account.transferLimit !== null;
  const currentStatement: CreditCardStatement | null =
    detail?.statements.find((item) => item.statementDate === account.statementDate) ?? null;
  const currentCharges = (detail?.charges ?? []).filter((charge) => charge.inCurrentPeriod);

  return (
    <Card>
      <CardContent className="space-y-5 p-4">
        <div className="flex items-center gap-2">
          <span
            className="flex h-8 w-8 items-center justify-center rounded-md bg-primary/10 text-primary"
            aria-hidden="true"
          >
            <CreditCard size={16} />
          </span>
          <div className="min-w-0 flex-1">
            <div className="font-medium">Льготный период</div>
            <div className="text-xs text-muted-foreground">
              Расчётный месяц 8–7, выписка 8-го, платёж 1-го числа следующего месяца
            </div>
          </div>
          {account.graceBurned && <StatusBadge status="burned" />}
        </div>

        {/* Условия: расчётный месяц, выписка, дата платежа, грейс */}
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
          <div className="space-y-0.5">
            <div className="text-xs text-muted-foreground">Расчётный месяц</div>
            <div className="font-medium tabular-nums">
              {detail
                ? `${formatDayMonth(detail.periodStart)} — ${formatDayMonth(detail.periodEnd)}`
                : "8–7"}
            </div>
          </div>
          <div className="space-y-0.5">
            <div className="text-xs text-muted-foreground">Выписка</div>
            <div className="font-medium tabular-nums">
              {detail ? formatDayMonth(detail.nextStatementDate) : "8-е число"}
            </div>
          </div>
          <div className="space-y-0.5">
            <div className="text-xs text-muted-foreground">Дата платежа</div>
            <div className="font-medium tabular-nums">
              {account.nearestPaymentDate
                ? formatDayMonth(account.nearestPaymentDate)
                : "1-е число"}
            </div>
          </div>
          <div className="space-y-0.5">
            <div className="text-xs text-muted-foreground">Грейс</div>
            <div className="font-medium tabular-nums">
              {account.gracePeriodDays ?? 55} дн.
              {account.graceDaysLeft !== null && (
                <span className="ml-1 text-xs font-normal text-muted-foreground">
                  осталось {account.graceDaysLeft} дн.
                </span>
              )}
            </div>
          </div>
        </div>

        {/* Лимит переводов за расчётный месяц — редактируется в любой момент */}
        {editingLimit ? (
          <div className="flex flex-wrap items-end gap-2 rounded-lg border bg-muted/30 p-3">
            <div className="space-y-1.5">
              <Label htmlFor="cc-transfer-limit">Лимит переводов в месяц, ₽</Label>
              <Input
                id="cc-transfer-limit"
                type="number"
                step="0.01"
                min="0"
                placeholder="Без лимита"
                className="w-48"
                value={limitDraft}
                onChange={(e) => setLimitDraft(e.target.value)}
              />
            </div>
            <Button
              type="button"
              size="sm"
              disabled={savingLimit}
              onClick={() => void saveLimit()}
            >
              {savingLimit ? "Сохраняем…" : "Сохранить"}
            </Button>
            <Button
              type="button"
              size="sm"
              variant="outline"
              disabled={savingLimit}
              onClick={() => setEditingLimit(false)}
            >
              Отмена
            </Button>
          </div>
        ) : (
          <div className="space-y-2 rounded-lg border bg-muted/30 p-3">
            <div className="flex items-center justify-between gap-2">
              <div className="text-sm font-medium">Лимит переводов за расчётный месяц</div>
              <Button type="button" size="sm" variant="outline" onClick={startEditLimit}>
                <Pencil size={14} />
                Изменить лимит
              </Button>
            </div>
            {!hasTransferLimit ? (
              <div className="text-xs text-muted-foreground">
                Лимит не задан — переводы с карты не ограничиваем
              </div>
            ) : (
              <>
                <div className="flex flex-wrap items-center gap-x-3 gap-y-0.5 text-xs text-muted-foreground">
                  <span>
                    Потрачено{" "}
                    <span className="font-medium tabular-nums text-foreground">
                      {formatMoney(account.transferLimitSpent ?? "0")} ₽
                    </span>
                  </span>
                  <span>
                    Осталось{" "}
                    <span className="font-medium tabular-nums text-foreground">
                      {formatMoney(account.transferLimitRemaining ?? "0")} ₽
                    </span>{" "}
                    из {formatMoney(account.transferLimit ?? "0")} ₽
                  </span>
                  {transferProgress !== null && transferProgress > 100 && (
                    <Badge variant="secondary" className="bg-destructive/10 text-destructive">
                      Лимит превышен
                    </Badge>
                  )}
                </div>
                <Progress
                  value={transferProgressValue}
                  className="h-1.5"
                  indicatorClassName={transferProgressValue >= 100 ? "bg-destructive" : undefined}
                />
              </>
            )}
          </div>
        )}

        {error && (
          <div
            role="alert"
            className="rounded-lg border border-destructive/40 bg-destructive/10 px-3 py-2 text-sm text-destructive"
          >
            {error}
          </div>
        )}

        {loading && !detail ? (
          <div className="rounded-md border border-dashed px-3 py-6 text-center text-xs text-muted-foreground">
            Загружаем данные по карте…
          </div>
        ) : detail ? (
          <>
            {/* Текущая выписка */}
            <div className="space-y-2 rounded-lg border p-3">
              <div className="flex items-center justify-between gap-2">
                <div className="text-sm font-medium">
                  Текущая выписка
                  {account.statementDate ? ` · ${formatDayMonth(account.statementDate)}` : ""}
                </div>
                {currentStatement && <StatusBadge status={currentStatement.status} />}
              </div>
              {currentStatement ? (
                <div className="grid gap-3 sm:grid-cols-3">
                  <div className="space-y-0.5">
                    <div className="text-xs text-muted-foreground">Начислено</div>
                    <div className="font-medium tabular-nums">
                      {formatMoney(currentStatement.charged)} ₽
                    </div>
                  </div>
                  <div className="space-y-0.5">
                    <div className="text-xs text-muted-foreground">Погашено</div>
                    <div className="font-medium tabular-nums">
                      {formatMoney(currentStatement.repaid)} ₽
                    </div>
                  </div>
                  <div className="space-y-0.5">
                    <div className="text-xs text-muted-foreground">
                      Остаток к {formatDayMonth(currentStatement.paymentDueDate)}
                    </div>
                    <div className="font-medium tabular-nums">
                      {formatMoney(currentStatement.outstanding)} ₽
                    </div>
                  </div>
                </div>
              ) : (
                <div className="text-xs text-muted-foreground">В этой выписке трат нет.</div>
              )}
            </div>

            {/* Траты расчётного месяца: покупки и переводы с карты */}
            <div className="space-y-2 border-t pt-3">
              <div className="flex items-center justify-between gap-2">
                <div className="text-sm font-medium">Расчётный месяц · траты и переводы</div>
                <div className="text-xs text-muted-foreground">
                  {formatDayMonth(detail.periodStart)} — {formatDayMonth(detail.periodEnd)}
                </div>
              </div>
              {currentCharges.length === 0 ? (
                <div className="rounded-md border border-dashed px-3 py-4 text-center text-xs text-muted-foreground">
                  В текущем расчётном месяце покупок и переводов с карты нет.
                </div>
              ) : (
                <div className="space-y-1">
                  {currentCharges.map((charge) => (
                    <div
                      key={`${charge.kind}-${charge.id}`}
                      className="flex items-center justify-between gap-2 rounded-md px-2 py-1 text-sm hover:bg-muted/40"
                    >
                      <div className="min-w-0">
                        <div className="truncate font-medium">
                          {charge.kind === "transfer"
                            ? `Перевод${charge.toAccountName ? ` в «${charge.toAccountName}»` : ""}`
                            : (charge.categoryName ?? "Покупка")}
                        </div>
                        <div className="truncate text-xs text-muted-foreground">
                          {formatDayMonth(charge.occurredAt.slice(0, 10))}
                          {` · грейс ${charge.graceDays} дн.`}
                          {` · погасить до ${formatDayMonth(charge.paymentDueDate)}`}
                          {charge.kind === "transfer" ? " · в грейс" : ""}
                        </div>
                      </div>
                      <div className="flex shrink-0 items-center gap-2">
                        <span className="font-medium tabular-nums text-expense">
                          −{formatMoney(charge.amount)} ₽
                        </span>
                        <StatusBadge status={charge.status} />
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </div>

            {/* Будущие платежи по непогашенным выпискам */}
            {detail.upcomingPayments.length > 0 && (
              <div className="space-y-2 border-t pt-3">
                <div className="text-sm font-medium">Будущие платежи</div>
                <div className="space-y-1">
                  {detail.upcomingPayments.map((payment) => (
                    <div
                      key={payment.statementDate}
                      className="flex items-center justify-between gap-2 rounded-md px-2 py-1 text-sm hover:bg-muted/40"
                    >
                      <div className="min-w-0">
                        <div className="truncate font-medium">
                          Погасить до {formatDayMonth(payment.paymentDueDate)}
                        </div>
                        <div className="truncate text-xs text-muted-foreground">
                          Выписка {formatDayMonth(payment.statementDate)} · начислено{" "}
                          {formatMoney(payment.charged)} ₽
                        </div>
                      </div>
                      <div className="flex shrink-0 items-center gap-2">
                        <span className="font-medium tabular-nums">
                          {formatMoney(payment.outstanding)} ₽
                        </span>
                        <StatusBadge status={payment.status} />
                      </div>
                    </div>
                  ))}
                </div>
              </div>
            )}

            {/* История выписок */}
            <div className="space-y-2 border-t pt-3">
              <div className="text-sm font-medium">Выписки</div>
              {detail.statements.length === 0 ? (
                <div className="rounded-md border border-dashed px-3 py-4 text-center text-xs text-muted-foreground">
                  Выписок пока нет — они формируются 8-го числа по тратам расчётного месяца.
                </div>
              ) : (
                <div className="space-y-1">
                  {detail.statements.map((statement) => (
                    <div
                      key={statement.statementDate}
                      className="flex items-center justify-between gap-2 rounded-md px-2 py-1 text-sm hover:bg-muted/40"
                    >
                      <div className="min-w-0">
                        <div className="truncate font-medium">
                          Выписка {formatDayMonth(statement.statementDate)}
                        </div>
                        <div className="truncate text-xs text-muted-foreground">
                          Начислено {formatMoney(statement.charged)} ₽ · погашено{" "}
                          {formatMoney(statement.repaid)} ₽ · остаток{" "}
                          {formatMoney(statement.outstanding)} ₽
                        </div>
                      </div>
                      <div className="flex shrink-0 items-center gap-2">
                        <span className="text-xs text-muted-foreground">
                          до {formatDayMonth(statement.paymentDueDate)}
                        </span>
                        <StatusBadge status={statement.status} />
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </div>
          </>
        ) : null}
      </CardContent>
    </Card>
  );
}

export default CreditCardPanel;
