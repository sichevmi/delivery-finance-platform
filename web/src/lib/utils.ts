import { type ClassValue, clsx } from "clsx";
import { twMerge } from "tailwind-merge";

/** Склейка классов Tailwind (shadcn/ui). */
export function cn(...inputs: ClassValue[]) {
  return twMerge(clsx(inputs));
}
