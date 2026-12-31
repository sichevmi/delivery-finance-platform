import type { Account, BonusProgram } from "../api/accounting";

/** Идентификаторы локальных логотипов из web/public/logos. */
export type BankBrandId =
  | "tinkoff"
  | "yandex"
  | "sber"
  | "alfa"
  | "vtb"
  | "raiffeisen"
  | "sovcombank"
  | "gazprombank"
  | "ozon";

/** Банк/программа, найденные по названию счёта или бонусной программе. */
export interface BankBrand {
  id: BankBrandId;
  title: string;
}

/** Эвристики по названию счёта: «Тинькофф Black», «Сбер Карта», «Yandex Pay» и т.п. */
const BRANDS: { id: BankBrandId; title: string; pattern: RegExp }[] = [
  { id: "tinkoff", title: "Тинькофф", pattern: /тинькофф|tinkoff|t-bank|т-банк|тбанк/i },
  { id: "yandex", title: "Яндекс", pattern: /яндекс|yandex/i },
  { id: "sber", title: "Сбер", pattern: /сбер|sber/i },
  { id: "alfa", title: "Альфа", pattern: /альфа|alfa|alpha/i },
  { id: "vtb", title: "ВТБ", pattern: /втб|vtb/i },
  { id: "raiffeisen", title: "Райффайзен", pattern: /райф|raiffeisen/i },
  { id: "sovcombank", title: "Совкомбанк", pattern: /совком|sovcom/i },
  { id: "gazprombank", title: "Газпромбанк", pattern: /газпром|gazprom/i },
  { id: "ozon", title: "Ozon", pattern: /озон|ozon/i },
];

/** Бонусная программа карты → бренд логотипа. */
const PROGRAM_BRAND: Record<BonusProgram, BankBrandId> = {
  yandex_pay: "yandex",
  tinkoff: "tinkoff",
};

/**
 * Бренд для карточки счёта: сначала по названию (эвристика), затем по
 * подключённой бонусной программе. null — логотипа нет, покажем иконку типа.
 */
export function detectBankBrand(account: Pick<Account, "name" | "bonusProgram">): BankBrand | null {
  const byName = BRANDS.find((brand) => brand.pattern.test(account.name));
  if (byName) return { id: byName.id, title: byName.title };

  if (account.bonusProgram) {
    const id = PROGRAM_BRAND[account.bonusProgram];
    const byProgram = BRANDS.find((brand) => brand.id === id);
    if (byProgram) return { id: byProgram.id, title: byProgram.title };
  }

  return null;
}

/** URL локального логотипа из web/public/logos. */
export function bankLogoUrl(id: BankBrandId): string {
  return `/logos/${id}.svg`;
}
