export class ApiError extends Error {
  status: number;
  code?: string;

  constructor(message: string, status: number, code?: string) {
    super(message);
    this.status = status;
    this.code = code;
  }
}

export async function apiGet<T>(path: string): Promise<T> {
  const res = await fetch(path);
  if (!res.ok) {
    let detail = `Request failed (${res.status})`;
    let code: string | undefined;
    try {
      const body = await res.json();
      if (body.detail) detail = body.detail;
      if (body.error) code = body.error;
    } catch {
      // ignore non-JSON error
    }
    throw new ApiError(detail, res.status, code);
  }
  return res.json() as Promise<T>;
}
