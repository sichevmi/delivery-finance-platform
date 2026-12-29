import { apiFetch } from "./client";

export type AccountType = "cash" | "card" | "savings" | "split" | "credit_card";
/** Вид категории/отчёта — только доход или расход. */
export type Kind = "income" | "expense";
/** Вид операции: у перевода нет категории, есть счёт-получатель. */
export type TransactionKind = Kind | "transfer";
export type ConditionType = "daily_spend";
export type InterestPayout = "daily";
export type TransactionSource =
  | "manual"
  | "interest"
  | "import"
  | "split_purchase"
  | "split_payment";
export type SplitFrequency = "monthly" | "biweekly";
export type SplitStrategy = "recalc" | "credit_next";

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
  /** Кредитный лимит (только для type="split"). */
  creditLimit: string | null;
  /** Счёт-источник платежей по умолчанию (только для type="split"). */
  paymentAccountId: number | null;
  /** Долг = сумма неоплаченных платежей активных покупок (split) или трат (credit_card). */
  debt: string | null;
  /** Доступно = creditLimit - debt (split, credit_card). */
  available: string | null;
  /** Ближайший платёж: дата (YYYY-MM-DD) и сумма pending-платежей на неё. */
  nearestPaymentDate: string | null;
  nearestPaymentAmount: string | null;
  // --- кредитная карта (условия льготного периода) ---
  /** День выписки (8) — только type="credit_card". */
  statementDay: number | null;
  /** День платежа (1) — только type="credit_card". */
  paymentDay: number | null;
  /** Длина грейса, дней (55). */
  gracePeriodDays: number | null;
  /** Лимит переводов за расчётный месяц (8–7). */
  transferLimit: string | null;
  // --- кредитная карта (вычисляемые поля) ---
  /** Последняя выписка (8-е, YYYY-MM-DD). */
  statementDate: string | null;
  /** Дней до ближайшей даты платежа (1-е). */
  graceDaysLeft: number | null;
  /** Грейс сгорел: долг выписки не погашен к дате платежа. */
  graceBurned: boolean | null;
  /** Переводов С карты за расчётный месяц (8–7). */
  transferLimitSpent: string | null;
  /** Осталось от лимита переводов (>= 0). */
  transferLimitRemaining: string | null;
  /** Потрачено / лимит * 100. */
  transferLimitProgress: number | null;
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
  creditLimit?: string | null;
  paymentAccountId?: number | null;
  /** Условия кредитной карты (только type="credit_card"): выписка 8-е, платёж 1-е. */
  statementDay?: number | null;
  paymentDay?: number | null;
  gracePeriodDays?: number | null;
  transferLimit?: string | null;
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
  /** Для перевода — счёт-источник (списание). */
  accountId: number;
  /** null у перевода: у перевода нет категории. */
  categoryId: number | null;
  /** Счёт-получатель перевода (зачисление); null для дохода/расхода. */
  toAccountId: number | null;
  transferGroupId: string | null;
  kind: TransactionKind;
  amount: string;
  occurredAt: string;
  comment: string | null;
  /** Источник операции: manual — вручную, interest — проценты, split_* — сплит. */
  source: TransactionSource;
  /** Пометка «%» / «Сплит»; операции сплита нельзя править и удалять вручную. */
  isSystem: boolean;
  createdAt: string | null;
  updatedAt: string | null;
}

export interface TransactionPayload {
  accountId?: number;
  categoryId?: number;
  toAccountId?: number;
  amount?: string;
  occurredAt?: string;
  comment?: string | null;
}

export interface TransferPayload {
  fromAccountId: number;
  toAccountId: number;
  amount: string;
  occurredAt: string;
  comment?: string | null;
}

export interface TransactionList {
  items: Transaction[];
  total: number;
  limit: number;
  offset: number;
  sumIncome: string;
  sumExpense: string;
  sumTransfer: string;
}

export interface TransactionFilters {
  dateFrom?: string;
  dateTo?: string;
  kind?: TransactionKind;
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

// ---------- Сплит (кредитная карта с лимитом) ----------

export interface SplitPreviewInput {
  amount: string;
  termMonths: number;
  frequency?: SplitFrequency;
  purchaseDate?: string;
  firstPaymentDate?: string | null;
}

export interface SplitScheduleItem {
  dueDate: string;
  amount: string;
}

export interface SplitPreview {
  firstPaymentDate: string;
  paymentsCount: number;
  paymentAmount: string;
  lastPaymentAmount: string;
  total: string;
  overpay: string;
  schedule: SplitScheduleItem[];
}

export interface SplitPurchasePayload {
  accountId: number;
  categoryId: number;
  amount: string;
  purchaseDate: string;
  termMonths: number;
  frequency?: SplitFrequency;
  firstPaymentDate?: string | null;
  comment?: string | null;
}

/** Статус платежа: paid — оплачен, overdue — просрочен, pending — ждёт оплаты. */
export type SplitPaymentStatus = "pending" | "paid" | "overdue";
/** early — оплачен раньше даты графика, scheduled — в срок или с опозданием. */
export type SplitPaidKind = "early" | "scheduled";

export interface SplitPayment {
  id: number;
  purchaseId: number;
  accountId: number;
  dueDate: string;
  amount: string;
  paid: boolean;
  paidDate: string | null;
  status: SplitPaymentStatus;
  paidKind: SplitPaidKind | null;
  transactionId: number | null;
}

export interface SplitPurchase {
  id: number;
  accountId: number;
  amount: string;
  purchaseDate: string;
  termMonths: number;
  frequency: SplitFrequency;
  firstPaymentDate: string;
  paymentAmount: string;
  status: "active" | "closed";
  transactionId: number | null;
  paidAmount: string;
  remainingAmount: string;
  paymentsPaid: number;
  paymentsTotal: number;
  /** Доля оплаченного, % (0..100). */
  progress: number;
  payments: SplitPayment[];
}

export interface SplitPayPayload {
  paymentIds: number[];
  fromAccountId?: number | null;
  paidDate?: string | null;
  comment?: string | null;
}

export interface SplitPrepayPayload {
  amount: string;
  strategy?: SplitStrategy;
  fromAccountId?: number | null;
  date?: string | null;
  comment?: string | null;
}

export interface SplitPayResult {
  transactionId: number | null;
  amount: string;
  purchase: SplitPurchase;
}

export interface SplitUpcomingItem {
  date: string;
  amount: string;
  count: number;
  isOverdue: boolean;
}

export interface SplitUpcoming {
  items: SplitUpcomingItem[];
  total: string;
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

export function createTransfer(payload: TransferPayload): Promise<Transaction> {
  return apiFetch<Transaction>("/accounting/transfers", {
    method: "POST",
    body: JSON.stringify(payload),
  });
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

// ---------- Сплит ----------

export function previewSplit(payload: SplitPreviewInput): Promise<SplitPreview> {
  return apiFetch<SplitPreview>("/accounting/split/preview", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function getSplitPurchases(accountId?: number): Promise<SplitPurchase[]> {
  return apiFetch<SplitPurchase[]>(`/accounting/split/purchases${buildQuery({ accountId })}`);
}

export function createSplitPurchase(payload: SplitPurchasePayload): Promise<SplitPurchase> {
  return apiFetch<SplitPurchase>("/accounting/split/purchases", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function deleteSplitPurchase(id: number): Promise<void> {
  return apiFetch<void>(`/accounting/split/purchases/${id}`, { method: "DELETE" });
}

export function prepaySplitPurchase(
  id: number,
  payload: SplitPrepayPayload,
): Promise<SplitPayResult> {
  return apiFetch<SplitPayResult>(`/accounting/split/purchases/${id}/prepay`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function paySplitPayments(payload: SplitPayPayload): Promise<SplitPayResult> {
  return apiFetch<SplitPayResult>("/accounting/split/payments/pay", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function getSplitUpcoming(accountId?: number, limit = 10): Promise<SplitUpcoming> {
  return apiFetch<SplitUpcoming>(`/accounting/split/upcoming${buildQuery({ accountId, limit })}`);
}

// ---------- Кредитная карта (грейс, выписка 8-е, платёж 1-е) ----------

/** Статус выписки/траты: paid — погашена, pending — ждёт платежа, burned — грейс сгорел. */
export type CreditCardStatus = "paid" | "pending" | "burned";

export interface CreditCardCharge {
  id: number;
  /** expense — покупка, transfer — перевод С карты. */
  kind: "expense" | "transfer";
  amount: string;
  occurredAt: string;
  comment: string | null;
  categoryId: number | null;
  categoryName: string | null;
  /** Счёт-получатель перевода С карты. */
  toAccountId: number | null;
  toAccountName: string | null;
  /** Выписка (8-е), в которую попадает трата. */
  statementDate: string;
  /** Дата платежа (1-е) — конец грейса. */
  paymentDueDate: string;
  /** Дней грейса от даты траты до даты платежа. */
  graceDays: number;
  status: CreditCardStatus;
  /** Попадает в текущий расчётный месяц (8–7). */
  inCurrentPeriod: boolean;
}

export interface CreditCardStatement {
  statementDate: string;
  paymentDueDate: string;
  charged: string;
  repaid: string;
  repaidOnTime: string;
  outstanding: string;
  status: CreditCardStatus;
}

export interface CreditCardDetail {
  account: Account;
  /** Начало текущего расчётного месяца (8-е). */
  periodStart: string;
  /** Конец текущего расчётного месяца (7-е). */
  periodEnd: string;
  /** Ближайшая выписка (8-е). */
  nextStatementDate: string;
  statements: CreditCardStatement[];
  charges: CreditCardCharge[];
  upcomingPayments: CreditCardStatement[];
  operations: Transaction[];
}

export function getCreditCardDetail(accountId: number, today?: string): Promise<CreditCardDetail> {
  return apiFetch<CreditCardDetail>(
    `/accounting/credit-card/${accountId}${buildQuery({ today })}`,
  );
}
