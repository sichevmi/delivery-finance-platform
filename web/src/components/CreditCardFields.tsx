import { CreditCard } from "lucide-react";
import type { Account, AccountPayload } from "../api/accounting";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { NO_PAYMENT_ACCOUNT } from "./SplitFields";

/** Значения полей блока «Кредитная карта» формы счёта (все строки). */
export interface CreditCardFormValues {
  /** Кредитный лимит, ₽. */
  creditLimit: string;
  /** Лимит переводов за расчётный месяц (8–7), ₽. */
  transferLimit: string;
  /** Счёт-источник погашений по умолчанию: id строкой, "" — не выбран. */
  paymentAccountId: string;
}

export const EMPTY_CREDIT_CARD_VALUES: CreditCardFormValues = {
  creditLimit: "",
  transferLimit: "",
  paymentAccountId: "",
};

const numToInput = (value: string | null): string =>
  value === null || value === undefined ? "" : String(Number(value));

/** Значения формы из счёта (денежные поля backend отдаёт как "100000.000"). */
export function creditCardValuesFromAccount(account: Account): CreditCardFormValues {
  return {
    creditLimit: numToInput(account.creditLimit),
    transferLimit: numToInput(account.transferLimit),
    paymentAccountId:
      account.paymentAccountId === null ? "" : String(account.paymentAccountId),
  };
}

const emptyToNull = (value: string): string | null => {
  const trimmed = value.trim();
  return trimmed === "" ? null : trimmed;
};

/** Поля «Кредитная карта» для payload счёта: пустые значения → null (очистка на backend). */
export function creditCardPayload(values: CreditCardFormValues): AccountPayload {
  const paymentAccountId = values.paymentAccountId.trim();
  return {
    creditLimit: emptyToNull(values.creditLimit),
    transferLimit: emptyToNull(values.transferLimit),
    paymentAccountId: paymentAccountId === "" ? null : Number(paymentAccountId),
  };
}

export interface CreditCardFieldsProps {
  values: CreditCardFormValues;
  onChange: (patch: Partial<CreditCardFormValues>) => void;
  /** Счета-источники погашений: активные, не сплит и не кредитные карты. */
  accounts: Account[];
  /** Префикс id для label/htmlFor, чтобы не пересекались id в разных формах. */
  idPrefix: string;
}

/**
 * Блок «Кредитная карта» формы счёта: кредитный лимит, лимит переводов
 * за расчётный месяц и счёт-источник погашений. Показывается только для type="credit_card".
 */
export function CreditCardFields({
  values,
  onChange,
  accounts,
  idPrefix,
}: CreditCardFieldsProps) {
  const selectValue = values.paymentAccountId || NO_PAYMENT_ACCOUNT;

  return (
    <div className="space-y-4 rounded-lg border bg-muted/30 p-4">
      <div className="flex items-center gap-2">
        <span
          className="flex h-7 w-7 items-center justify-center rounded-md bg-primary/10 text-primary"
          aria-hidden="true"
        >
          <CreditCard size={15} />
        </span>
        <div className="space-y-0.5">
          <div className="text-sm font-medium">Кредитная карта</div>
          <div className="text-xs text-muted-foreground">
            Льготный период: выписка 8-го, платёж 1-го числа следующего месяца, грейс до 55 дней
          </div>
        </div>
      </div>

      <div className="grid gap-4 sm:grid-cols-2">
        <div className="space-y-1.5">
          <Label htmlFor={`${idPrefix}-credit-card-limit`}>Кредитный лимит, ₽</Label>
          <Input
            id={`${idPrefix}-credit-card-limit`}
            type="number"
            step="0.01"
            min="0"
            placeholder="100000"
            value={values.creditLimit}
            onChange={(e) => onChange({ creditLimit: e.target.value })}
          />
          <p className="text-xs text-muted-foreground">
            Доступно = лимит − долг по покупкам и переводам с карты
          </p>
        </div>

        <div className="space-y-1.5">
          <Label htmlFor={`${idPrefix}-transfer-limit`}>Лимит переводов в месяц, ₽</Label>
          <Input
            id={`${idPrefix}-transfer-limit`}
            type="number"
            step="0.01"
            min="0"
            placeholder="Например, 50000"
            value={values.transferLimit}
            onChange={(e) => onChange({ transferLimit: e.target.value })}
          />
          <p className="text-xs text-muted-foreground">
            Считается за расчётный месяц (8–7), можно не задавать — тогда без лимита
          </p>
        </div>

        <div className="space-y-1.5 sm:col-span-2">
          <Label htmlFor={`${idPrefix}-credit-payment-account`}>Счёт для погашений</Label>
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
              aria-label="Счёт для погашений"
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
            Счёт-источник по умолчанию — с него удобно гасить долг по карте
          </p>
        </div>
      </div>
    </div>
  );
}

export default CreditCardFields;
