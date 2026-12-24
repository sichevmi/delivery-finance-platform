const moneyFormatter = new Intl.NumberFormat("ru-RU", {
  minimumFractionDigits: 2,
  maximumFractionDigits: 2,
});

/** Форматирует денежное значение (строка Decimal или число) в "1 234,50". */
export function formatMoney(value: string | number): string {
  const numeric = typeof value === "number" ? value : Number(value);
  if (Number.isNaN(numeric)) return "0,00";
  return moneyFormatter.format(numeric);
}

/** Текущая дата в формате YYYY-MM-DD (для input type="date"). */
export function todayIso(): string {
  const now = new Date();
  const offset = now.getTimezoneOffset();
  return new Date(now.getTime() - offset * 60_000).toISOString().slice(0, 10);
}

/** Первое число текущего месяца в формате YYYY-MM-DD. */
export function monthStartIso(): string {
  const now = new Date();
  const offset = now.getTimezoneOffset();
  return new Date(now.getFullYear(), now.getMonth(), 1, 0, 0, 0, -offset * 60_000)
    .toISOString()
    .slice(0, 10);
}

/** Текущие дата и время в формате YYYY-MM-DDTHH:mm (для input type="datetime-local"). */
export function nowLocalInput(): string {
  const now = new Date();
  const offset = now.getTimezoneOffset();
  return new Date(now.getTime() - offset * 60_000).toISOString().slice(0, 16);
}
