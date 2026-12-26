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

/** Компактный формат для осей графиков: 1500 → «1,5 тыс.», 1200000 → «1,2 млн». */
export function formatCompact(value: number): string {
  if (!Number.isFinite(value)) return "0";
  const abs = Math.abs(value);
  if (abs >= 1_000_000) {
    return `${(value / 1_000_000).toLocaleString("ru-RU", { maximumFractionDigits: 1 })} млн`;
  }
  if (abs >= 1_000) {
    return `${(value / 1_000).toLocaleString("ru-RU", { maximumFractionDigits: 1 })} тыс.`;
  }
  return String(value);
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

/** Последнее число текущего месяца в формате YYYY-MM-DD. */
export function monthEndIso(): string {
  const now = new Date();
  const lastDay = new Date(now.getFullYear(), now.getMonth() + 1, 0);
  const offset = lastDay.getTimezoneOffset();
  return new Date(lastDay.getTime() - offset * 60_000).toISOString().slice(0, 10);
}

/** Текущие дата и время в формате YYYY-MM-DDTHH:mm (для input type="datetime-local"). */
export function nowLocalInput(): string {
  const now = new Date();
  const offset = now.getTimezoneOffset();
  return new Date(now.getTime() - offset * 60_000).toISOString().slice(0, 16);
}

/** Первое января текущего года в формате YYYY-MM-DD. */
export function yearStartIso(): string {
  return `${new Date().getFullYear()}-01-01`;
}

/** ISO-строка (дата или datetime) → «23 декабря». Даты трактуются как UTC. */
export function formatDayMonth(iso: string): string {
  const datePart = iso.slice(0, 10);
  const parsed = new Date(`${datePart}T00:00:00Z`);
  if (Number.isNaN(parsed.getTime())) return datePart;
  return new Intl.DateTimeFormat("ru-RU", {
    day: "numeric",
    month: "long",
    timeZone: "UTC",
  }).format(parsed);
}

/** ISO-строка (дата или datetime) → «23 дек.» (для осей графиков). */
export function formatDayShort(iso: string): string {
  const datePart = iso.slice(0, 10);
  const parsed = new Date(`${datePart}T00:00:00Z`);
  if (Number.isNaN(parsed.getTime())) return datePart;
  return new Intl.DateTimeFormat("ru-RU", {
    day: "numeric",
    month: "short",
    timeZone: "UTC",
  }).format(parsed);
}

/** Список дней YYYY-MM-DD включительно от from до to (не больше maxDays). */
export function eachDayIso(from: string, to: string, maxDays = 400): string[] {
  const days: string[] = [];
  const start = new Date(`${from}T00:00:00Z`);
  const end = new Date(`${to}T00:00:00Z`);
  if (Number.isNaN(start.getTime()) || Number.isNaN(end.getTime()) || start > end) {
    return days;
  }
  for (const cursor = new Date(start); cursor <= end; cursor.setUTCDate(cursor.getUTCDate() + 1)) {
    if (days.length >= maxDays) break;
    days.push(cursor.toISOString().slice(0, 10));
  }
  return days;
}
