import { clsx, type ClassValue } from "clsx"
import { twMerge } from "tailwind-merge"

export function cn(...inputs: ClassValue[]) {
  return twMerge(clsx(inputs))
}


export function formatFileSize(size: number, language: string) {
  const megabytes = size / 1024 / 1024;
  const [value, unit] = megabytes < 1 ? [Math.max(size / 1024, 0.1), "KB"] : [megabytes, "MB"];
  return `${value.toLocaleString(language, { maximumFractionDigits: 1 })} ${unit}`;
}