import { ArrowDownToLine } from "lucide-react";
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
import { Switch } from "@/components/ui/switch";

/** Значения полей блока «Авто-пополнение» формы счёта (все строки). */
export interface FundingFormValues {
  /** Счёт-источник пополнения (накопительный): id строкой, "" — не выбран. */
  fundingAccountId: string;
  /** Авто-пополнение включено. */
  fundingEnabled: boolean;
  /** Лимит пополнений за календарный месяц, ₽ ("" — без лимита). */
  fundingLimit: string;
}

/** Радикс-селект не умеет пустое значение — «счёт не выбран» кодируем сентинелом. */
export const NO_FUNDING_ACCOUNT = "none";

export const EMPTY_FUNDING_VALUES: FundingFormValues = {
  fundingAccountId: "",
  fundingEnabled: false,
  fundingLimit: "",
};

const numToInput = (value: string | null): string =>
  value === null || value === undefined ? "" : String(Number(value));

/** Значения формы из счёта (лимит backend отдаёт как "3000.000"). */
export function fundingValuesFromAccount(account: Account): FundingFormValues {
  return {
    fundingAccountId:
      account.fundingAccountId === null || account.fundingAccountId === undefined
        ? ""
        : String(account.fundingAccountId),
    fundingEnabled: Boolean(account.fundingEnabled),
    fundingLimit: numToInput(account.fundingLimit),
  };
}

const emptyToNull = (value: string): string | null => {
  const trimmed = value.trim();
  return trimmed === "" ? null : trimmed;
};

/** Поля «Авто-пополнение» для payload счёта: пустые значения → null. */
export function fundingPayload(values: FundingFormValues): AccountPayload {
  const fundingAccountId = values.fundingAccountId.trim();
  return {
    fundingAccountId: fundingAccountId === "" ? null : Number(fundingAccountId),
    fundingEnabled: values.fundingEnabled,
    fundingLimit: emptyToNull(values.fundingLimit),
  };
}

export interface FundingFieldsProps {
  values: FundingFormValues;
  onChange: (patch: Partial<FundingFormValues>) => void;
  /** Счета-источники: активные накопительные счета. */
  accounts: Account[];
  /** Префикс id для label/htmlFor, чтобы не пересекались id в разных формах. */
  idPrefix: string;
}

/**
 * Блок «Авто-пополнение» формы счёта: счёт-источник (накопительный счёт),
 * переключатель и месячный лимит. Показывается только для type="card".
 */
export function FundingFields({ values, onChange, accounts, idPrefix }: FundingFieldsProps) {
  const selectValue = values.fundingAccountId || NO_FUNDING_ACCOUNT;

  return (
    <div className="space-y-4 rounded-lg border bg-muted/30 p-4">
      <div className="flex items-center gap-2">
        <span
          className="flex h-7 w-7 items-center justify-center rounded-md bg-primary/10 text-primary"
          aria-hidden="true"
        >
          <ArrowDownToLine size={15} />
        </span>
        <div className="space-y-0.5">
          <div className="text-sm font-medium">Авто-пополнение</div>
          <div className="text-xs text-muted-foreground">
            При нехватке средств на расход или перевод недостающее переводится с накопительного
            счёта
          </div>
        </div>
      </div>

      <div className="flex items-center justify-between gap-3">
        <Label htmlFor={`${idPrefix}-funding-enabled`} className="text-sm font-normal">
          Включить авто-пополнение
        </Label>
        <Switch
          id={`${idPrefix}-funding-enabled`}
          checked={values.fundingEnabled}
          onCheckedChange={(checked) => onChange({ fundingEnabled: checked })}
        />
      </div>

      <div className="grid gap-4 sm:grid-cols-2">
        <div className="space-y-1.5">
          <Label htmlFor={`${idPrefix}-funding-account`}>Счёт-источник</Label>
          <Select
            value={selectValue}
            onValueChange={(value) =>
              onChange({
                fundingAccountId: value === NO_FUNDING_ACCOUNT ? "" : value,
              })
            }
          >
            <SelectTrigger id={`${idPrefix}-funding-account`} aria-label="Счёт-источник">
              <SelectValue placeholder="Не выбран" />
            </SelectTrigger>
            <SelectContent>
              <SelectItem value={NO_FUNDING_ACCOUNT}>Не выбран</SelectItem>
              {accounts.map((account) => (
                <SelectItem key={account.id} value={String(account.id)}>
                  {account.name}
                </SelectItem>
              ))}
            </SelectContent>
          </Select>
          <p className="text-xs text-muted-foreground">
            Только накопительные счета — с них переводится недостающая сумма
          </p>
        </div>

        <div className="space-y-1.5">
          <Label htmlFor={`${idPrefix}-funding-limit`}>Лимит за месяц, ₽</Label>
          <Input
            id={`${idPrefix}-funding-limit`}
            type="number"
            step="0.01"
            min="0"
            placeholder="без лимита"
            value={values.fundingLimit}
            onChange={(e) => onChange({ fundingLimit: e.target.value })}
          />
          <p className="text-xs text-muted-foreground">
            Сумма всех авто-пополнений за календарный месяц; пусто — без лимита
          </p>
        </div>
      </div>
    </div>
  );
}

export default FundingFields;
