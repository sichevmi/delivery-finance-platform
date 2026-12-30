import { Landmark } from "lucide-react";
import { useEffect, useState } from "react";
import * as api from "../api/accounting";
import type { Account, AccountPayload, CreditPaymentType, CreditPreview } from "../api/accounting";
import { ApiError } from "../api/client";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { formatDayMonth, formatMoney } from "../utils/format";
import { NO_PAYMENT_ACCOUNT } from "./SplitFields";

/** Значения полей блока «Кредит» формы счёта (все строки). */
export interface CreditFormValues {
  /** Сумма кредита, ₽ (уходит в creditLimit). */
  amount: string;
  /** Ставка, % годовых. */
  interestRate: string;
  /** Срок кредита, месяцев. */
  termMonths: string;
  /** Тип платежей: аннуитет (равные) или дифференцированный. */
  paymentType: CreditPaymentType;
  /** Дата первого платежа (YYYY-MM-DD). */
  firstPaymentDate: string;
  /** Счёт-источник платежей по умолчанию: id строкой, "" — не выбран. */
  paymentAccountId: string;
}

/** Первое число следующего месяца (YYYY-MM-DD) — дата первого платежа по умолчанию. */
export function defaultFirstPaymentDate(): string {
  const now = new Date();
  const next = new Date(now.getFullYear(), now.getMonth() + 1, 1);
  const offset = next.getTimezoneOffset();
  return new Date(next.getTime() - offset * 60_000).toISOString().slice(0, 10);
}

export const EMPTY_CREDIT_VALUES: CreditFormValues = {
  amount: "",
  interestRate: "",
  termMonths: "12",
  paymentType: "annuity",
  firstPaymentDate: defaultFirstPaymentDate(),
  paymentAccountId: "",
};

const numToInput = (value: string | null): string =>
  value === null || value === undefined ? "" : String(Number(value));

/** Значения формы из счёта (денежные поля backend отдаёт как "500000.000"). */
export function creditValuesFromAccount(account: Account): CreditFormValues {
  return {
    amount: numToInput(account.creditLimit),
    interestRate: numToInput(account.interestRate),
    termMonths: account.termMonths === null ? "" : String(account.termMonths),
    paymentType: account.paymentType ?? "annuity",
    firstPaymentDate: account.firstPaymentDate ? account.firstPaymentDate.slice(0, 10) : "",
    paymentAccountId:
      account.paymentAccountId === null ? "" : String(account.paymentAccountId),
  };
}

const emptyToNull = (value: string): string | null => {
  const trimmed = value.trim();
  return trimmed === "" ? null : trimmed;
};

/** Поля «Кредит» для payload счёта: пустые значения → null (очистка на backend). */
export function creditPayload(values: CreditFormValues): AccountPayload {
  const paymentAccountId = values.paymentAccountId.trim();
  const term = values.termMonths.trim();
  const firstPaymentDate = values.firstPaymentDate.trim();
  return {
    creditLimit: emptyToNull(values.amount),
    interestRate: emptyToNull(values.interestRate),
    termMonths: term === "" ? null : Number(term),
    paymentType: values.paymentType,
    firstPaymentDate: firstPaymentDate === "" ? null : firstPaymentDate,
    paymentAccountId: paymentAccountId === "" ? null : Number(paymentAccountId),
  };
}

/** Проверка обязательных условий кредита перед сохранением (те же требования, что на backend). */
export function creditValuesError(values: CreditFormValues): string | null {
  if (values.amount.trim() === "" || Number(values.amount) <= 0) {
    return "Для счёта «Кредит» укажите сумму кредита";
  }
  if (values.interestRate.trim() === "") {
    return "Для счёта «Кредит» укажите ставку";
  }
  if (values.termMonths.trim() === "" || Number(values.termMonths) < 1) {
    return "Для счёта «Кредит» укажите срок в месяцах";
  }
  if (values.firstPaymentDate.trim() === "") {
    return "Для счёта «Кредит» укажите дату первого платежа";
  }
  if (values.paymentAccountId.trim() === "") {
    return "Для счёта «Кредит» укажите счёт для платежей";
  }
  return null;
}

export interface CreditFieldsProps {
  values: CreditFormValues;
  onChange: (patch: Partial<CreditFormValues>) => void;
  /** Счета-источники платежей: активные, не сплит, не кредитная карта и не кредит. */
  accounts: Account[];
  /** Префикс id для label/htmlFor, чтобы не пересекались id в разных формах. */
  idPrefix: string;
}

/**
 * Блок «Кредит» формы счёта: сумма, ставка, срок, тип платежей, дата первого
 * платежа и счёт-источник. Показывается только для type="credit".
 * График предпросчитывается сразу по введённым условиям.
 */
export function CreditFields({ values, onChange, accounts, idPrefix }: CreditFieldsProps) {
  const [preview, setPreview] = useState<CreditPreview | null>(null);
  const [previewError, setPreviewError] = useState<string | null>(null);
  const [previewLoading, setPreviewLoading] = useState(false);

  const selectValue = values.paymentAccountId || NO_PAYMENT_ACCOUNT;
  const amountValue = Number(values.amount);
  const rateValue = Number(values.interestRate);
  const termValue = Number(values.termMonths);
  const canPreview =
    values.amount.trim() !== "" &&
    values.interestRate.trim() !== "" &&
    values.termMonths.trim() !== "" &&
    Number.isFinite(amountValue) &&
    amountValue > 0 &&
    Number.isFinite(rateValue) &&
    rateValue >= 0 &&
    Number.isFinite(termValue) &&
    termValue >= 1;

  useEffect(() => {
    if (!canPreview) {
      setPreview(null);
      setPreviewError(null);
      setPreviewLoading(false);
      return;
    }
    let cancelled = false;
    const timer = window.setTimeout(async () => {
      setPreviewLoading(true);
      try {
        const data = await api.previewCredit({
          amount: values.amount,
          interestRate: values.interestRate,
          termMonths: termValue,
          paymentType: values.paymentType,
          firstPaymentDate: values.firstPaymentDate || undefined,
        });
        if (cancelled) return;
        setPreview(data);
        setPreviewError(null);
      } catch (err) {
        if (cancelled) return;
        setPreview(null);
        setPreviewError(
          err instanceof ApiError ? err.message : "Не удалось рассчитать график платежей",
        );
      } finally {
        if (!cancelled) setPreviewLoading(false);
      }
    }, 300);
    return () => {
      cancelled = true;
      window.clearTimeout(timer);
    };
  }, [
    canPreview,
    values.amount,
    values.interestRate,
    termValue,
    values.paymentType,
    values.firstPaymentDate,
  ]);

  const firstPayment = preview?.schedule[0];
  const lastPayment = preview?.schedule[preview.schedule.length - 1];

  return (
    <div className="space-y-4 rounded-lg border bg-muted/30 p-4">
      <div className="flex items-center gap-2">
        <span
          className="flex h-7 w-7 items-center justify-center rounded-md bg-primary/10 text-primary"
          aria-hidden="true"
        >
          <Landmark size={15} />
        </span>
        <div className="space-y-0.5">
          <div className="text-sm font-medium">Кредит</div>
          <div className="text-xs text-muted-foreground">
            Сумма, ставка и срок — график платежей считается сразу
          </div>
        </div>
      </div>

      <div className="grid gap-4 sm:grid-cols-2">
        <div className="space-y-1.5">
          <Label htmlFor={`${idPrefix}-credit-amount`}>Сумма кредита, ₽</Label>
          <Input
            id={`${idPrefix}-credit-amount`}
            type="number"
            step="0.01"
            min="0.01"
            placeholder="500000"
            value={values.amount}
            onChange={(e) => onChange({ amount: e.target.value })}
          />
          <p className="text-xs text-muted-foreground">
            На эту сумму вырастет счёт-источник при выдаче кредита
          </p>
        </div>

        <div className="space-y-1.5">
          <Label htmlFor={`${idPrefix}-credit-rate`}>Ставка, % годовых</Label>
          <Input
            id={`${idPrefix}-credit-rate`}
            type="number"
            step="0.01"
            min="0"
            placeholder="15.9"
            value={values.interestRate}
            onChange={(e) => onChange({ interestRate: e.target.value })}
          />
          <p className="text-xs text-muted-foreground">0% — беспроцентный кредит</p>
        </div>

        <div className="space-y-1.5">
          <Label htmlFor={`${idPrefix}-credit-term`}>Срок, мес</Label>
          <Input
            id={`${idPrefix}-credit-term`}
            type="number"
            step="1"
            min="1"
            max="600"
            placeholder="12"
            value={values.termMonths}
            onChange={(e) => onChange({ termMonths: e.target.value })}
          />
        </div>

        <div className="space-y-1.5">
          <Label htmlFor={`${idPrefix}-credit-payment-type`}>Тип платежей</Label>
          <Select
            value={values.paymentType}
            onValueChange={(value) => onChange({ paymentType: value as CreditPaymentType })}
          >
            <SelectTrigger
              id={`${idPrefix}-credit-payment-type`}
              aria-label="Тип платежей по кредиту"
            >
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              <SelectItem value="annuity">Аннуитет — равные платежи</SelectItem>
              <SelectItem value="differentiated">Дифференцированный — платёж уменьшается</SelectItem>
            </SelectContent>
          </Select>
          <p className="text-xs text-muted-foreground">
            {values.paymentType === "annuity"
              ? "Платёж одинаковый весь срок, проценты — на остаток долга"
              : "Основной долг равными частями, проценты — на остаток долга"}
          </p>
        </div>
        <div className="space-y-1.5">
          <Label htmlFor={`${idPrefix}-credit-first-date`}>Дата первого платежа</Label>
          <Input
            id={`${idPrefix}-credit-first-date`}
            type="date"
            value={values.firstPaymentDate}
            onChange={(e) => onChange({ firstPaymentDate: e.target.value })}
          />
          <p className="text-xs text-muted-foreground">Дальше платежи раз в месяц в это число</p>
        </div>

        <div className="space-y-1.5">
          <Label htmlFor={`${idPrefix}-credit-payment-account`}>Счёт для платежей</Label>
          <Select
            value={selectValue}
            onValueChange={(value) =>
              onChange({
                paymentAccountId: value === NO_PAYMENT_ACCOUNT ? "" : value,
              })
            }
          >
            <SelectTrigger
              id={`${idPrefix}-credit-payment-account`}
              aria-label="Счёт для платежей по кредиту"
            >
              <SelectValue placeholder="Не выбран" />
            </SelectTrigger>
            <SelectContent>
              <SelectItem value={NO_PAYMENT_ACCOUNT}>Не выбран</SelectItem>
              {accounts.map((account) => (
                <SelectItem key={account.id} value={String(account.id)}>
                  {account.name}
                </SelectItem>
              ))}
            </SelectContent>
          </Select>
          <p className="text-xs text-muted-foreground">
            С него придут деньги при выдаче и с него пойдут платежи
          </p>
        </div>
      </div>

      {previewError && (
        <div
          role="alert"
          className="rounded-lg border border-destructive/40 bg-destructive/10 px-4 py-3 text-sm text-destructive"
        >
          {previewError}
        </div>
      )}

      {previewLoading && !preview && (
        <p className="text-xs text-muted-foreground">Считаем график платежей…</p>
      )}

      {preview && (
        <div className="space-y-2 rounded-lg border bg-background p-3">
          <div className="grid gap-3 sm:grid-cols-2">
            <div>
              <div className="text-xs text-muted-foreground">
                {preview.paymentType === "annuity" ? "Платёж в месяц" : "Первый платёж"}
              </div>
              <div className="font-medium tabular-nums">
                {formatMoney(preview.monthlyPayment)} ₽
              </div>
            </div>
            <div>
              <div className="text-xs text-muted-foreground">Переплата по процентам</div>
              <div className="font-medium tabular-nums text-expense">
                {formatMoney(preview.totalInterest)} ₽
              </div>
            </div>
            <div>
              <div className="text-xs text-muted-foreground">Всего к выплате</div>
              <div className="font-medium tabular-nums">{formatMoney(preview.totalPayment)} ₽</div>
            </div>
            <div>
              <div className="text-xs text-muted-foreground">Первый / последний платёж</div>
              <div className="font-medium tabular-nums">
                {firstPayment ? formatMoney(firstPayment.amount) : "0,00"} ₽ /{" "}
                {lastPayment ? formatMoney(lastPayment.amount) : "0,00"} ₽
              </div>
            </div>
          </div>
          <p className="text-xs text-muted-foreground">
            {preview.schedule.length} платежей, первый — {formatDayMonth(preview.firstPaymentDate)}
          </p>
        </div>
      )}
    </div>
  );
}

export default CreditFields;
