export class RequestError extends Error {
  constructor(message, status, code) {
    super(message);
    this.status = status;
    this.code = code;
  }
}

export async function request(path, options = {}) {
  const headers = { ...options.headers };
  if (options.body) {
    headers["Content-Type"] = "application/json";
  }
  const response = await fetch(path, { ...options, headers });
  if (response.status === 204) {
    return null;
  }
  let payload;
  try {
    payload = await response.json();
  } catch {
    if (!response.ok) {
      throw new RequestError(`Request failed (${response.status})`, response.status);
    }
    throw new RequestError(
      "The server returned an invalid JSON response.",
      response.status,
    );
  }
  if (!response.ok) {
    const error =
      payload && typeof payload === "object" ? payload.error : undefined;
    throw new RequestError(
      error && typeof error.message === "string"
        ? error.message
        : `Request failed (${response.status})`,
      response.status,
      error?.code,
    );
  }
  if (payload === null || typeof payload !== "object") {
    throw new RequestError(
      "The server returned an unexpected response.",
      response.status,
    );
  }
  return payload;
}
