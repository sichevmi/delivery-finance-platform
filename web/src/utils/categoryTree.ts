import type { Category, Kind } from "../api/accounting";

/** Дерево категорий: корни по видам, потомки по id, индекс по id. */
export interface CategoryTree {
  roots: Record<Kind, Category[]>;
  children: Map<number, Category[]>;
  byId: Map<number, Category>;
}

/** Строит дерево из плоского списка (сироты без видимого родителя попадают в корень). */
export function buildCategoryTree(categories: Category[]): CategoryTree {
  const byId = new Map<number, Category>();
  const children = new Map<number, Category[]>();
  const roots: Record<Kind, Category[]> = { expense: [], income: [] };
  const sorted = [...categories].sort((a, b) => a.name.localeCompare(b.name, "ru"));
  sorted.forEach((category) => byId.set(category.id, category));
  sorted.forEach((category) => {
    const parent = category.parentId != null ? byId.get(category.parentId) : undefined;
    if (parent && parent.id !== category.id) {
      const list = children.get(parent.id);
      if (list) list.push(category);
      else children.set(parent.id, [category]);
    } else {
      roots[category.kind].push(category);
    }
  });
  return { roots, children, byId };
}

/** Категория и все её потомки (защита от циклов через visited-множество). */
export function collectCategoryDescendants(tree: CategoryTree, id: number): Set<number> {
  const result = new Set<number>();
  const stack: number[] = [id];
  while (stack.length > 0) {
    const current = stack.pop() as number;
    if (result.has(current)) continue;
    result.add(current);
    (tree.children.get(current) ?? []).forEach((child) => stack.push(child.id));
  }
  return result;
}
