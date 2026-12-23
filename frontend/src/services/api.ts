import type { Cart, Order, OrderPreview, ToolTraceEntry, UserProfile } from "../types";

const TOKEN_KEY = "twiggy_genie_token";

export function getStoredToken(): string | null {
  return localStorage.getItem(TOKEN_KEY);
}

export function setStoredToken(token: string | null): void {
  if (token) {
    localStorage.setItem(TOKEN_KEY, token);
  } else {
    localStorage.removeItem(TOKEN_KEY);
  }
}

async function apiFetch<T>(path: string, options: RequestInit = {}): Promise<T> {
  const token = getStoredToken();
  const headers: Record<string, string> = {
    "Content-Type": "application/json",
    ...(options.headers as Record<string, string> | undefined),
  };
  if (token) {
    headers["Authorization"] = `Bearer ${token}`;
  }

  const res = await fetch(path, { ...options, headers });
  if (!res.ok) {
    let detail = `Request failed (${res.status})`;
    try {
      const body = await res.json();
      detail = body.detail || detail;
    } catch {
      // ignore non-json error body
    }
    throw new Error(detail);
  }
  return res.json() as Promise<T>;
}

export async function signup(payload: {
  email: string;
  name: string;
  password: string;
  diet: string;
  allergens: string[];
  city: string;
  address: string;
  default_budget: number;
}): Promise<{ access_token: string; user: UserProfile }> {
  return apiFetch("/api/auth/signup", { method: "POST", body: JSON.stringify(payload) });
}

export async function login(payload: {
  email: string;
  password: string;
}): Promise<{ access_token: string; user: UserProfile }> {
  return apiFetch("/api/auth/login", { method: "POST", body: JSON.stringify(payload) });
}

export async function logout(): Promise<void> {
  try {
    await apiFetch("/api/auth/logout", { method: "POST" });
  } finally {
    setStoredToken(null);
  }
}

export async function getMe(): Promise<UserProfile> {
  return apiFetch("/api/auth/me");
}

export async function updateProfile(payload: Partial<UserProfile>): Promise<UserProfile> {
  return apiFetch("/api/profile", { method: "PUT", body: JSON.stringify(payload) });
}

export async function fetchCart(): Promise<Cart> {
  return apiFetch("/api/cart");
}

export async function updateCartItem(dishId: string, quantity: number): Promise<Cart> {
  return apiFetch(`/api/cart/items/${dishId}`, {
    method: "PUT",
    body: JSON.stringify({ quantity }),
  });
}

export async function removeCartItem(dishId: string): Promise<Cart> {
  return apiFetch(`/api/cart/items/${dishId}`, { method: "DELETE" });
}

export async function clearCart(): Promise<Cart> {
  return apiFetch("/api/cart", { method: "DELETE" });
}

export async function previewOrder(): Promise<OrderPreview> {
  return apiFetch("/api/orders/preview", { method: "POST" });
}

export async function placeOrder(
  confirmationId: string,
  highValueConfirmed = false
): Promise<Order> {
  return apiFetch("/api/orders", {
    method: "POST",
    body: JSON.stringify({
      confirmation_id: confirmationId,
      high_value_confirmed: highValueConfirmed,
    }),
  });
}

export async function listOrders(): Promise<Order[]> {
  return apiFetch("/api/orders");
}

export async function cancelOrder(orderId: string): Promise<Order> {
  return apiFetch(`/api/orders/${orderId}/cancel`, { method: "POST" });
}

export async function resetAgentChat(sessionId = "default"): Promise<void> {
  await apiFetch(`/api/agent/reset?session_id=${encodeURIComponent(sessionId)}`, {
    method: "POST",
  });
}

export interface StreamCallbacks {
  onToolCall?: (entry: ToolTraceEntry) => void;
  onToolResult?: (entry: ToolTraceEntry) => void;
  onToken?: (text: string) => void;
  onCartUpdated?: (cart: Cart) => void;
  onDone?: (payload: { reply: string; tool_trace: ToolTraceEntry[]; cart: Cart }) => void;
  onError?: (detail: string) => void;
}

export async function streamAgentChat(
  message: string,
  sessionId: string,
  callbacks: StreamCallbacks
): Promise<void> {
  const token = getStoredToken();
  const res = await fetch("/api/agent/chat/stream", {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
    },
    body: JSON.stringify({ message, session_id: sessionId }),
  });

  if (!res.ok || !res.body) {
    let detail = `Stream failed (${res.status})`;
    try {
      const err = await res.json();
      detail = err.detail || detail;
    } catch {
      // ignore
    }
    callbacks.onError?.(detail);
    return;
  }

  const reader = res.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";

  while (true) {
    const { value, done } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });

    const lines = buffer.split("\n\n");
    buffer = lines.pop() ?? "";

    for (const block of lines) {
      const dataLine = block
        .split("\n")
        .find((l) => l.startsWith("data: "));
      if (!dataLine) continue;
      const raw = dataLine.slice(6);
      try {
        const evt = JSON.parse(raw);
        if (evt.type === "tool_call") callbacks.onToolCall?.(evt);
        else if (evt.type === "tool_result") callbacks.onToolResult?.(evt);
        else if (evt.type === "token") callbacks.onToken?.(evt.text);
        else if (evt.type === "cart_updated") callbacks.onCartUpdated?.(evt.cart);
        else if (evt.type === "done") callbacks.onDone?.(evt);
        else if (evt.type === "error") callbacks.onError?.(evt.detail || "Agent error");
      } catch {
        // ignore malformed SSE chunk
      }
    }
  }
}
