import { Percent } from "lucide-react";
import type { Account, AccountPayload, ConditionType } from "../api/accounting";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";

/** Значения полей блока «Проценты» формы накопительного счёта (все строки). */
export interface InterestFormValues {
  /** Базовая ставка, % годовых. */
  interestRate: string;
  /** Промо-ставка, % годовых. */
  interestRatePromo: string;
  /** Дата окончания промо (YYYY-MM-DD). */
  promoUntil: string;
  /** Условная ставка, % годовых. */
  interestRateConditional: string;
  /** Счёт-условие: id строкой, "" — не выбран. */
  conditionAccountId: string;
  /** Тип условия: "daily_spend" или "". */
  conditionType: string;
  /** Порог суммы расходов за день. */
  conditionAmount: string;
}

/** Радикс-селект не умеет пустое значение — «счёт не выбран» кодируем сентинелом. */
export const NO_CONDITION_ACCOUNT = "none";

export const EMPTY_INTEREST_VALUES: InterestFormValues = {
  interestRate: "",
  interestRatePromo: "",
  promoUntil: "",
  interestRateConditional: "",
  conditionAccountId: "",
  conditionType: "",
  conditionAmount: "",
};

const numToInput = (value: string | null): string =>
  value === null || value === undefined ? "" : String(Number(value));

/** Значения формы из счёта (ставки backend отдаёт как "13.000"). */
export function interestValuesFromAccount(account: Account): InterestFormValues {
  return {
    interestRate: numToInput(account.interestRate),
    interestRatePromo: numToInput(account.interestRatePromo),
    promoUntil: account.promoUntil ?? "",
    interestRateConditional: numToInput(account.interestRateConditional),
    conditionAccountId:
      account.conditionAccountId === null ? "" : String(account.conditionAccountId),
    conditionType: account.conditionType ?? "",
    conditionAmount: numToInput(account.conditionAmount),
  };
}

const emptyToNull = (value: string): string | null => {
  const trimmed = value.trim();
  return trimmed === "" ? null : trimmed;
};

/** Поля «Проценты» для payload счёта: пустые значения → null (очистка на backend). */
export function interestPayload(values: InterestFormValues): AccountPayload {
  const conditionAccountId = values.conditionAccountId.trim();
  return {
    interestRate: emptyToNull(values.interestRate),
    interestRatePromo: emptyToNull(values.interestRatePromo),
    promoUntil: emptyToNull(values.promoUntil),
    interestRateConditional: emptyToNull(values.interestRateConditional),
    conditionAccountId: conditionAccountId === "" ? null : Number(conditionAccountId),
    conditionType: (emptyToNull(values.conditionType) as ConditionType | null) ?? null,
    conditionAmount: emptyToNull(values.conditionAmount),
  };
}

export type RateMode = "promo" | "conditional" | "base";

export interface ActiveRateInfo {
  rate: string;
  mode: RateMode;
}

/**
 * Действующая ставка на сегодня (зеркало backend-effective_rate, но без условия
 * по расходам: на клиенте история расходов за день не считается — показываем
 * условную ставку как «потенциальную»).
 */
export function activeRateInfo(account: Account, today = new Date()): ActiveRateInfo | null {
  const promo = account.interestRatePromo === null ? null : Number(account.interestRatePromo);
  const promoUntil = account.promoUntil;
  if (promo !== null && promo > 0 && promoUntil) {
    // promoUntil — дата включительно; сравниваем в UTC-дате, как backend.
    const until = new Date(`${promoUntil}T23:59:59Z`);
    if (!Number.isNaN(until.getTime()) && until.getTime() >= today.getTime()) {
      return { rate: String(promo), mode: "promo" };
    }
  }
  const base = account.interestRate === null ? null : Number(account.interestRate);
  if (base === null) return null;
  return { rate: String(base), mode: "base" };
}

/** Проценты за день по ставке (годовых, %) — для прогноза в UI. */
export function dailyForecast(balance: string, rate: string): number {
  const value = (Number(balance) * Number(rate)) / 100 / 365;
  return Number.isFinite(value) ? Math.round(value * 100) / 100 : 0;
}

export interface InterestFieldsProps {
  values: InterestFormValues;
  onChange: (patch: Partial<InterestFormValues>) => void;
  /** Счета, доступные как счёт-условие (активные, кроме самого счёта). */
  accounts: Account[];
  /** Префикс id для label/htmlFor, чтобы не пересекались id в разных формах. */
  idPrefix: string;
}

/**
 * Блок «Проценты» формы счёта: базовая / промо / условная ставка, срок промо,
 * счёт-условие и порог расходов. Показывается только для type="savings".
 */
export function InterestFields({
  values,
  onChange,
  accounts,
  idPrefix,
}: InterestFieldsProps) {
  const conditionSelectValue = values.conditionAccountId || NO_CONDITION_ACCOUNT;

  return (
    <div className="space-y-4 rounded-lg border bg-muted/30 p-4">
      <div className="flex items-center gap-2">
        <span
          className="flex h-7 w-7 items-center justify-center rounded-md bg-primary/10 text-primary"
          aria-hidden="true"
        >
          <Percent size={15} />
        </span>
        <div className="space-y-0.5">
          <div className="text-sm font-medium">Проценты</div>
          <div className="text-xs text-muted-foreground">
            Начисление раз в день за прошедший день; ставки — % годовых
          </div>
        </div>
      </div>

      <div className="grid gap-4 sm:grid-cols-2">
        <div className="space-y-1.5">
          <Label htmlFor={`${idPrefix}-interest-rate`}>Базовая ставка, % годовых</Label>
          <Input
            id={`${idPrefix}-interest-rate`}
            type="number"
            step="0.001"
            min="0"
            max="1000"
            placeholder="13"
            value={values.interestRate}
            onChange={(e) => onChange({ interestRate: e.target.value })}
          />
        </div>

        <div className="space-y-1.5">
          <Label htmlFor={`${idPrefix}-interest-rate-promo`}>Промо-ставка, % годовых</Label>
          <Input
            id={`${idPrefix}-interest-rate-promo`}
            type="number"
            step="0.001"
            min="0"
            max="1000"
            placeholder="20"
            value={values.interestRatePromo}
            onChange={(e) => onChange({ interestRatePromo: e.target.value })}
          />
        </div>

        <div className="space-y-1.5">
          <Label htmlFor={`${idPrefix}-promo-until`}>Промо действует до</Label>
          <Input
            id={`${idPrefix}-promo-until`}
            type="date"
            value={values.promoUntil}
            onChange={(e) => onChange({ promoUntil: e.target.value })}
          />
        </div>

        <div className="space-y-1.5">
          <Label htmlFor={`${idPrefix}-interest-rate-conditional`}>
            Условная ставка, % годовых
          </Label>
          <Input
            id={`${idPrefix}-interest-rate-conditional`}
            type="number"
            step="0.001"
            min="0"
            max="1000"
            placeholder="16"
            value={values.interestRateConditional}
            onChange={(e) => onChange({ interestRateConditional: e.target.value })}
          />
        </div>
      </div>

      <div className="grid gap-4 sm:grid-cols-2">
        <div className="space-y-1.5">
          <Label htmlFor={`${idPrefix}-condition-account`}>Счёт-условие</Label>
          <Select
            value={conditionSelectValue}
            onValueChange={(value) =>
              onChange({
                conditionAccountId: value === NO_CONDITION_ACCOUNT ? "" : value,
                // При выборе счёта подставляем тип условия по умолчанию
                conditionType:
                  value === NO_CONDITION_ACCOUNT
                    ? ""
                    : values.conditionType || "daily_spend",
              })
            }
          >
            <SelectTrigger id={`${idPrefix}-condition-account`} aria-label="Счёт-условие">
              <SelectValue placeholder="Не выбран" />
            </SelectTrigger>
            <SelectContent>
              <SelectItem value={NO_CONDITION_ACCOUNT}>Не выбран</SelectItem>
              {accounts.map((account) => (
                <SelectItem key={account.id} value={String(account.id)}>
                  {account.name}
                </SelectItem>
              ))}
            </SelectContent>
          </Select>
          <p className="text-xs text-muted-foreground">
            Если за день по этому счёту был расход — начисляется условная ставка
          </p>
        </div>

        <div className="space-y-1.5">
          <Label htmlFor={`${idPrefix}-condition-amount`}>Порог расходов, ₽</Label>
          <Input
            id={`${idPrefix}-condition-amount`}
            type="number"
            step="0.01"
            min="0"
            placeholder="Без порога"
            value={values.conditionAmount}
            onChange={(e) => onChange({ conditionAmount: e.target.value })}
          />
          <p className="text-xs text-muted-foreground">
            Если пусто — достаточно любого расхода за день
          </p>
        </div>
      </div>
    </div>
  );
}

export default InterestFields;
