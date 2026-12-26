import { apiFetch } from "./client";

export type AccountType = "cash" | "card" | "savings";
export type Kind = "income" | "expense";
export type ConditionType = "daily_spend";
export type InterestPayout = "daily";
export type TransactionSource = "manual" | "interest" | "import";

// Денежные поля приходят с backend как Decimal (в JSON — строка "123.45"),
// поэтому в интерфейсах они типизированы как string и парсятся через Number().
// Ставки процентов — в процентах годовых ("13.000" = 13% годовых).

export interface Account {
  id: number;
  name: string;
  type: AccountType;
  currency: string;
  initialBalance: string;
  balance: string;
  /** Базовая ставка, % годовых (только для type="savings"). */
  interestRate: string | null;
  /** Промо-ставка, % годовых; действует по promoUntil включительно. */
  interestRatePromo: string | null;
  /** Дата окончания промо (YYYY-MM-DD). */
  promoUntil: string | null;
  /** Условная ставка, % годовых: если по conditionAccountId был расход за день. */
  interestRateConditional: string | null;
  conditionAccountId: number | null;
  interestPayout: InterestPayout;
  conditionType: ConditionType | null;
  /** Порог суммы расходов за день для условной ставки. */
  conditionAmount: string | null;
  isArchived: boolean;
  createdAt: string | null;
  updatedAt: string | null;
}

export interface AccountPayload {
  name?: string;
  type?: AccountType;
  currency?: string;
  initialBalance?: string;
  interestRate?: string | null;
  interestRatePromo?: string | null;
  promoUntil?: string | null;
  interestRateConditional?: string | null;
  conditionAccountId?: number | null;
  interestPayout?: InterestPayout;
  conditionType?: ConditionType | null;
  conditionAmount?: string | null;
  isArchived?: boolean;
}

export interface Category {
  id: number;
  name: string;
  kind: Kind;
  parentId: number | null;
  icon: string | null;
  color: string | null;
  /** Системная категория («Проценты по вкладу») — нельзя архивировать/удалить. */
  isSystem: boolean;
  isArchived: boolean;
  createdAt: string | null;
  updatedAt: string | null;
}

export interface CategoryPayload {
  name?: string;
  kind?: Kind;
  parentId?: number | null;
  icon?: string | null;
  color?: string | null;
  isArchived?: boolean;
}

export interface Transaction {
  id: number;
  accountId: number;
  categoryId: number;
  kind: Kind;
  amount: string;
  occurredAt: string;
  comment: string | null;
  /** Источник операции: manual — вручную, interest — начисление процентов. */
  source: TransactionSource;
  /** Пометка «%» (начисление процентов); редактирование/удаление не блокирует. */
  isSystem: boolean;
  createdAt: string | null;
  updatedAt: string | null;
}

export interface TransactionPayload {
  accountId?: number;
  categoryId?: number;
  amount?: string;
  occurredAt?: string;
  comment?: string | null;
}

export interface TransactionList {
  items: Transaction[];
  total: number;
  limit: number;
  offset: number;
  sumIncome: string;
  sumExpense: string;
}

export interface TransactionFilters {
  dateFrom?: string;
  dateTo?: string;
  kind?: Kind;
  categoryId?: number;
  accountId?: number;
  source?: TransactionSource;
  q?: string;
  limit?: number;
  offset?: number;
}

export interface ReportSummary {
  income: string;
  expense: string;
  balance: string;
  transactionsCount: number;
}

export interface CategoryReportItem {
  categoryId: number;
  name: string;
  amount: string;
  share: number;
}

export interface CategoryReport {
  kind: Kind;
  total: string;
  items: CategoryReportItem[];
}

export interface MonthlyPoint {
  month: number;
  label: string;
  income: string;
  expense: string;
  balance: string;
}

export interface MonthlyReport {
  year: number;
  months: MonthlyPoint[];
}

export interface DailyPoint {
  date: string; // YYYY-MM-DD (UTC)
  amount: string;
}

export interface DailyReport {
  kind: Kind;
  total: string;
  items: DailyPoint[];
}

function buildQuery(params: Record<string, string | number | boolean | undefined | null>): string {
  const search = new URLSearchParams();
  Object.entries(params).forEach(([key, value]) => {
    if (value !== undefined && value !== null && value !== "") {
      search.set(key, String(value));
    }
  });
  const query = search.toString();
  return query ? `?${query}` : "";
}

// ---------- Счета ----------

export function getAccounts(includeArchived = false): Promise<Account[]> {
  return apiFetch<Account[]>(`/accounting/accounts${buildQuery({ includeArchived: includeArchived || undefined })}`);
}

export function createAccount(payload: AccountPayload): Promise<Account> {
  return apiFetch<Account>("/accounting/accounts", { method: "POST", body: JSON.stringify(payload) });
}

export function updateAccount(id: number, payload: AccountPayload): Promise<Account> {
  return apiFetch<Account>(`/accounting/accounts/${id}`, {
    method: "PATCH",
    body: JSON.stringify(payload),
  });
}

export function deleteAccount(id: number): Promise<void> {
  return apiFetch<void>(`/accounting/accounts/${id}`, { method: "DELETE" });
}

// ---------- Категории ----------

export function getCategories(kind?: Kind, includeArchived = false): Promise<Category[]> {
  const query = buildQuery({ kind, includeArchived: includeArchived || undefined });
  return apiFetch<Category[]>(`/accounting/categories${query}`);
}

export function createCategory(payload: CategoryPayload): Promise<Category> {
  return apiFetch<Category>("/accounting/categories", { method: "POST", body: JSON.stringify(payload) });
}

export function updateCategory(id: number, payload: CategoryPayload): Promise<Category> {
  return apiFetch<Category>(`/accounting/categories/${id}`, {
    method: "PATCH",
    body: JSON.stringify(payload),
  });
}

export function deleteCategory(id: number): Promise<void> {
  return apiFetch<void>(`/accounting/categories/${id}`, { method: "DELETE" });
}

// ---------- Операции ----------

export function getTransactions(filters: TransactionFilters = {}): Promise<TransactionList> {
  const query = buildQuery({
    dateFrom: filters.dateFrom,
    dateTo: filters.dateTo,
    kind: filters.kind,
    categoryId: filters.categoryId,
    accountId: filters.accountId,
    source: filters.source,
    q: filters.q,
    limit: filters.limit,
    offset: filters.offset,
  });
  return apiFetch<TransactionList>(`/accounting/transactions${query}`);
}

export function createTransaction(payload: TransactionPayload): Promise<Transaction> {
  return apiFetch<Transaction>("/accounting/transactions", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function updateTransaction(id: number, payload: TransactionPayload): Promise<Transaction> {
  return apiFetch<Transaction>(`/accounting/transactions/${id}`, {
    method: "PATCH",
    body: JSON.stringify(payload),
  });
}

export function deleteTransaction(id: number): Promise<void> {
  return apiFetch<void>(`/accounting/transactions/${id}`, { method: "DELETE" });
}

// ---------- Отчёты ----------

export function getReportSummary(dateFrom?: string, dateTo?: string): Promise<ReportSummary> {
  return apiFetch<ReportSummary>(`/accounting/reports/summary${buildQuery({ dateFrom, dateTo })}`);
}

export function getReportByCategory(
  kind: Kind,
  dateFrom?: string,
  dateTo?: string,
): Promise<CategoryReport> {
  return apiFetch<CategoryReport>(
    `/accounting/reports/by-category${buildQuery({ kind, dateFrom, dateTo })}`,
  );
}

export function getReportMonthly(year: number): Promise<MonthlyReport> {
  return apiFetch<MonthlyReport>(`/accounting/reports/monthly${buildQuery({ year })}`);
}

export function getReportDaily(
  kind: Kind,
  dateFrom?: string,
  dateTo?: string,
): Promise<DailyReport> {
  return apiFetch<DailyReport>(`/accounting/reports/daily${buildQuery({ kind, dateFrom, dateTo })}`);
}
