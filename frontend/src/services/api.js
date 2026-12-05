const BASE = import.meta.env.VITE_API_URL || "http://localhost:8001";
export async function api(
  path,
  { method = "GET", body, user, raw = false, language } = {},
) {
  const response = await fetch(BASE + path, {
    method,
    headers: {
      "Content-Type": "application/json",
      ...(user ? { "X-User-Id": user.id } : {}),
      ...(language ? { "Accept-Language": language } : {}),
    },
    ...(body === undefined ? {} : { body: JSON.stringify(body) }),
  });
  if (!response.ok) {
    const e = await response.json().catch(() => ({}));
    if (response.status >= 500)
      throw new Error("Serviço temporariamente indisponível. Tente novamente.");
    throw new Error(
      typeof e.detail === "string"
        ? e.detail
        : JSON.stringify(e.detail || `HTTP ${response.status}`),
    );
  }
  if (raw) return response;
  if (response.status === 204) return null;
  return response.json();
}
export async function streamGuia(body, user, onEvent, signal, language) {
  const r = await fetch(BASE + "/api/v1/roteiros/stream-guia", {
    method: "POST",
    signal,
    headers: {
      "Content-Type": "application/json",
      "X-User-Id": user.id,
      "Accept-Language": language || "pt",
    },
    body: JSON.stringify(body),
  });
  if (!r.ok || !r.body)
    throw new Error("O guia está indisponível. Tente novamente mais tarde.");
  const reader = r.body.getReader(),
    decoder = new TextDecoder();
  let buffer = "";
  try {
    while (true) {
      const { done, value } = await reader.read();
      buffer += decoder.decode(value || new Uint8Array(), { stream: !done });
      const parts = buffer.split("\n\n");
      buffer = parts.pop();
      for (const part of parts) {
        const data = part
          .split("\n")
          .filter((l) => l.startsWith("data: "))
          .map((l) => l.slice(6))
          .join("\n");
        if (data) {
          const e = JSON.parse(data);
          onEvent(e);
        }
      }
      if (done) break;
    }
  } finally {
    await reader.cancel();
    reader.releaseLock();
  }
}
