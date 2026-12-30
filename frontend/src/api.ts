import { useEffect, useState } from "react";
const base = import.meta.env.DEV ? "/api" : "";
export class Failure extends Error {
  status: number;
  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
}
export async function request<T>(
  path: string,
  token = "",
  body?: unknown,
  signal?: AbortSignal,
): Promise<T> {
  const headers = new Headers();
  if (token) headers.set("Authorization", "Bearer " + token);
  if (body !== undefined && !(body instanceof File))
    headers.set("Content-Type", "application/json");
  if (body instanceof File) headers.set("Content-Type", "application/pdf");
  const timeout = AbortSignal.timeout(50000);
  const res = await fetch(base + path, {
    headers,
    method: body === undefined ? "GET" : "POST",
    cache: "no-store",
    redirect: "error",
    body: body instanceof File ? body : JSON.stringify(body),
    signal: signal ? AbortSignal.any([timeout, signal]) : timeout,
  });
  const value = await res.json().catch(() => null);
  if (!res.ok) {
    if (res.status === 401 && token)
      window.dispatchEvent(new Event("session-expired"));
    throw new Failure(
      res.status,
      typeof value?.detail === "string"
        ? value.detail
        : "Request failed (" + res.status + ")",
    );
  }
  return value as T;
}
export function useData<T>(
  path: string,
  token: string,
  version = 0,
  search?: string,
) {
  const key = JSON.stringify([path, version, search]);
  const [result, setResult] = useState<{
    key: string;
    data?: T;
    error?: string;
  }>();
  useEffect(() => {
    const ctrl = new AbortController();
    request<T>(
      path,
      token,
      search === undefined ? undefined : { q: search },
      ctrl.signal,
    )
      .then((data) => {
        if (!ctrl.signal.aborted) setResult({ key, data });
      })
      .catch((e) => {
        if (!ctrl.signal.aborted) setResult({ key, error: e.message });
      });
    return () => ctrl.abort();
  }, [key, token, path, search]);
  return result?.key === key ? result : { data: undefined, error: undefined };
}
