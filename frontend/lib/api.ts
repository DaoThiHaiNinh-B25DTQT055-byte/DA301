/**
 * Centralized API configuration for Next.js Frontend (Vercel / Local).
 * Reads from `process.env.NEXT_PUBLIC_API_URL` and falls back to `http://localhost:8000`.
 */

export const API_URL: string = (
  process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000"
).replace(/\/+$/, "");

export function apiEndpoint(path: string): string {
  const normalized = path.startsWith("/") ? path : `/${path}`;
  return `${API_URL}${normalized}`;
}
