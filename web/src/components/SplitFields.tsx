import { Split } from "lucide-react";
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

/** Значения полей блока «Сплит» формы счёта (все строки). */
export interface SplitFormValues {
  /** Кредитный лимит, ₽. */
  creditLimit: string;
  /** Счёт-источник платежей по умолчанию: id строкой, "" — не выбран. */
  paymentAccountId: string;
}

/** Радикс-селект не умеет пустое значение — «счёт не выбран» кодируем сентинелом. */
export const NO_PAYMENT_ACCOUNT = "none";

export const EMPTY_SPLIT_VALUES: SplitFormValues = {
  creditLimit: "",
  paymentAccountId: "",
};

const numToInput = (value: string | null): string =>
  value === null || value === undefined ? "" : String(Number(value));

/** Значения формы из счёта (лимит backend отдаёт как "100000.000"). */
export function splitValuesFromAccount(account: Account): SplitFormValues {
  return {
    creditLimit: numToInput(account.creditLimit),
    paymentAccountId:
      account.paymentAccountId === null ? "" : String(account.paymentAccountId),
  };
}

const emptyToNull = (value: string): string | null => {
  const trimmed = value.trim();
  return trimmed === "" ? null : trimmed;
};

/** Поля «Сплит» для payload счёта: пустые значения → null (очистка на backend). */
export function splitPayload(values: SplitFormValues): AccountPayload {
  const paymentAccountId = values.paymentAccountId.trim();
  return {
    creditLimit: emptyToNull(values.creditLimit),
    paymentAccountId: paymentAccountId === "" ? null : Number(paymentAccountId),
  };
}

export interface SplitFieldsProps {
  values: SplitFormValues;
  onChange: (patch: Partial<SplitFormValues>) => void;
  /** Счета-источники платежей: активные и не сплит-счета. */
  accounts: Account[];
  /** Префикс id для label/htmlFor, чтобы не пересекались id в разных формах. */
  idPrefix: string;
}

/**
 * Блок «Сплит» формы счёта: кредитный лимит и счёт-источник платежей
 * по умолчанию. Показывается только для type="split".
 */
export function SplitFields({ values, onChange, accounts, idPrefix }: SplitFieldsProps) {
  const selectValue = values.paymentAccountId || NO_PAYMENT_ACCOUNT;

  return (
    <div className="space-y-4 rounded-lg border bg-muted/30 p-4">
      <div className="flex items-center gap-2">
        <span
          className="flex h-7 w-7 items-center justify-center rounded-md bg-primary/10 text-primary"
          aria-hidden="true"
        >
          <Split size={15} />
        </span>
        <div className="space-y-0.5">
          <div className="text-sm font-medium">Сплит</div>
          <div className="text-xs text-muted-foreground">
            Кредитный лимит и счёт, с которого по умолчанию списываются платежи
          </div>
        </div>
      </div>

      <div className="grid gap-4 sm:grid-cols-2">
        <div className="space-y-1.5">
          <Label htmlFor={`${idPrefix}-credit-limit`}>Кредитный лимит, ₽</Label>
          <Input
            id={`${idPrefix}-credit-limit`}
            type="number"
            step="0.01"
            min="0"
            placeholder="100000"
            value={values.creditLimit}
            onChange={(e) => onChange({ creditLimit: e.target.value })}
          />
          <p className="text-xs text-muted-foreground">
            Доступно = лимит − долг по неоплаченным платежам
          </p>
        </div>

        <div className="space-y-1.5">
          <Label htmlFor={`${idPrefix}-payment-account`}>Счёт для платежей</Label>
          <Select
            value={selectValue}
            onValueChange={(value) =>
              onChange({
                paymentAccountId: value === NO_PAYMENT_ACCOUNT ? "" : value,
              })
            }
          >
            <SelectTrigger id={`${idPrefix}-payment-account`} aria-label="Счёт для платежей">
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
            Если не задан — счёт-источник выбирается при оплате
          </p>
        </div>
      </div>
    </div>
  );
}

export default SplitFields;
