import React, { useEffect, useRef, useState } from "react";
import {
  Bot,
  ChevronDown,
  ChevronRight,
  RotateCcw,
  Send,
  Sparkles,
  Terminal,
  User as UserIcon,
} from "lucide-react";
import { resetAgentChat, streamAgentChat } from "../services/api";
import type { Cart, ChatMessage, ToolTraceEntry, UserProfile } from "../types";
import { MarkdownMessage } from "./MarkdownMessage";

interface ChatPanelProps {
  user: UserProfile;
  onCartUpdated: (cart: Cart) => void;
  onOrderPlaced: () => void;
}

const EXAMPLE_PROMPTS = [
  "Order something spicy under ₹300 that arrives in 30 minutes",
  "Find top rated restaurants in my city",
  "Show me a light meal within my budget",
  "Preview my order",
];

export const ChatPanel: React.FC<ChatPanelProps> = ({
  user,
  onCartUpdated,
  onOrderPlaced,
}) => {
  const [messages, setMessages] = useState<ChatMessage[]>([
    {
      id: "welcome",
      role: "assistant",
      content: `Hi ${user.name}! Tell me what you're craving in ${user.city}. I'll respect your ${user.diet} diet, blocked allergens (${user.allergens.length ? user.allergens.join(", ") : "none"}), and ₹${user.default_budget} budget.`,
    },
  ]);
  const [input, setInput] = useState("");
  const [sending, setSending] = useState(false);
  const [expandedTrace, setExpandedTrace] = useState<Record<string, boolean>>({});
  const bottomRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages]);

  const sendMessage = async (text: string) => {
    const trimmed = text.trim();
    if (!trimmed || sending) return;

    const userMsg: ChatMessage = {
      id: `u_${Date.now()}`,
      role: "user",
      content: trimmed,
    };
    const assistantId = `a_${Date.now()}`;
    const assistantMsg: ChatMessage = {
      id: assistantId,
      role: "assistant",
      content: "",
      toolTrace: [],
      streaming: true,
    };

    setMessages((prev) => [...prev, userMsg, assistantMsg]);
    setInput("");
    setSending(true);

    const liveTrace: ToolTraceEntry[] = [];

    await streamAgentChat(trimmed, "default", {
      onToolCall: (entry) => {
        liveTrace.push({ name: entry.name, args: entry.args });
        setMessages((prev) =>
          prev.map((m) =>
            m.id === assistantId ? { ...m, toolTrace: [...liveTrace] } : m
          )
        );
      },
      onToolResult: (entry) => {
        const idx = liveTrace.findIndex(
          (t) => t.name === entry.name && t.ok === undefined
        );
        if (idx >= 0) {
          liveTrace[idx] = entry;
        } else {
          liveTrace.push(entry);
        }
        if (entry.name === "place_order" && entry.ok) {
          onOrderPlaced();
        }
        setMessages((prev) =>
          prev.map((m) =>
            m.id === assistantId ? { ...m, toolTrace: [...liveTrace] } : m
          )
        );
      },
      onToken: (chunk) => {
        setMessages((prev) =>
          prev.map((m) =>
            m.id === assistantId ? { ...m, content: m.content + chunk } : m
          )
        );
      },
      onCartUpdated: (cart) => {
        onCartUpdated(cart);
      },
      onDone: (payload) => {
        onCartUpdated(payload.cart);
        setMessages((prev) =>
          prev.map((m) =>
            m.id === assistantId
              ? {
                  ...m,
                  content: payload.reply,
                  toolTrace: payload.tool_trace,
                  streaming: false,
                }
              : m
          )
        );
      },
      onError: (detail) => {
        setMessages((prev) =>
          prev.map((m) =>
            m.id === assistantId
              ? {
                  ...m,
                  content: detail,
                  streaming: false,
                  error: true,
                }
              : m
          )
        );
      },
    });

    setSending(false);
  };

  const handleReset = async () => {
    await resetAgentChat("default");
    setMessages([
      {
        id: `welcome_${Date.now()}`,
        role: "assistant",
        content: `Conversation cleared. What would you like to order in ${user.city}?`,
      },
    ]);
  };

  return (
    <div className="flex flex-col h-full bg-[#FAF8F5]">
      <header className="px-5 py-3.5 bg-white border-b border-stone-200 flex items-center justify-between">
        <div>
          <h2 className="text-base font-bold text-[#1C1917] flex items-center gap-2">
            <Sparkles className="w-4 h-4 text-[#E85D2A]" />
            Genie Ordering Assistant
          </h2>
          <p className="text-xs text-stone-500">
            Natural-language search, live cart updates, and explicit confirmation
          </p>
        </div>
        <button
          onClick={handleReset}
          className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-medium text-stone-600 hover:bg-stone-100 border border-stone-200 transition"
        >
          <RotateCcw className="w-3.5 h-3.5" />
          New Chat
        </button>
      </header>

      <div className="flex-1 overflow-y-auto p-4 md:p-6 space-y-4">
        {messages.length <= 1 && (
          <div className="flex flex-wrap gap-2 pb-2">
            {EXAMPLE_PROMPTS.map((prompt) => (
              <button
                key={prompt}
                onClick={() => sendMessage(prompt)}
                className="text-left text-xs px-3 py-2 rounded-xl bg-white border border-stone-200 hover:border-[#E85D2A] hover:text-[#3B1F5E] transition shadow-sm"
              >
                {prompt}
              </button>
            ))}
          </div>
        )}

        {messages.map((msg) => {
          const isUser = msg.role === "user";
          const hasTrace = (msg.toolTrace?.length ?? 0) > 0;
          const traceOpen = !!expandedTrace[msg.id];
          return (
            <div
              key={msg.id}
              className={`flex gap-3 ${isUser ? "justify-end" : "justify-start"}`}
            >
              {!isUser && (
                <div className="w-8 h-8 rounded-xl bg-[#3B1F5E] text-white flex items-center justify-center shrink-0 mt-0.5">
                  <Bot className="w-4 h-4" />
                </div>
              )}

              <div
                className={`max-w-[85%] space-y-2 ${
                  isUser ? "items-end" : "items-start"
                }`}
              >
                {hasTrace && (
                  <div className="rounded-xl bg-stone-900 text-stone-200 text-xs overflow-hidden border border-stone-700">
                    <button
                      type="button"
                      onClick={() =>
                        setExpandedTrace((prev) => ({
                          ...prev,
                          [msg.id]: !prev[msg.id],
                        }))
                      }
                      className="w-full flex items-center justify-between px-3 py-1.5 bg-stone-800/80 hover:bg-stone-800 transition"
                    >
                      <span className="flex items-center gap-1.5 font-mono text-[11px] text-amber-300">
                        <Terminal className="w-3.5 h-3.5" />
                        Tool Trace ({msg.toolTrace!.length})
                      </span>
                      {traceOpen ? (
                        <ChevronDown className="w-3.5 h-3.5" />
                      ) : (
                        <ChevronRight className="w-3.5 h-3.5" />
                      )}
                    </button>
                    {traceOpen && (
                      <div className="p-2.5 space-y-2 font-mono text-[11px] max-h-60 overflow-y-auto">
                        {msg.toolTrace!.map((t, idx) => (
                          <div
                            key={`${t.name}_${idx}`}
                            className="border-l-2 border-[#E85D2A] pl-2"
                          >
                            <div className="flex items-center gap-2">
                              <span className="text-emerald-400 font-semibold">
                                {t.name}
                              </span>
                              <span className="text-stone-400">
                                {JSON.stringify(t.args)}
                              </span>
                            </div>
                            {t.ok !== undefined && (
                              <div
                                className={`mt-0.5 truncate ${
                                  t.ok ? "text-stone-300" : "text-red-400"
                                }`}
                              >
                                {t.ok ? "✓ ok" : "✗ rejected"}
                              </div>
                            )}
                          </div>
                        ))}
                      </div>
                    )}
                  </div>
                )}

                <div
                  className={`rounded-2xl px-4 py-3 text-sm leading-relaxed shadow-sm ${
                    isUser
                      ? "bg-[#3B1F5E] text-white whitespace-pre-wrap"
                      : msg.error
                      ? "bg-red-50 border border-red-200 text-red-800 whitespace-pre-wrap"
                      : "bg-white border border-stone-200 text-stone-800"
                  }`}
                >
                  {isUser || msg.error ? (
                    msg.content
                  ) : msg.content ? (
                    <MarkdownMessage content={msg.content} />
                  ) : msg.streaming ? (
                    "Thinking..."
                  ) : (
                    ""
                  )}
                </div>
              </div>

              {isUser && (
                <div className="w-8 h-8 rounded-xl bg-[#E85D2A] text-white flex items-center justify-center shrink-0 mt-0.5">
                  <UserIcon className="w-4 h-4" />
                </div>
              )}
            </div>
          );
        })}
        <div ref={bottomRef} />
      </div>

      <form
        onSubmit={(e) => {
          e.preventDefault();
          sendMessage(input);
        }}
        className="p-4 bg-white border-t border-stone-200 flex gap-2"
      >
        <input
          type="text"
          value={input}
          disabled={sending}
          onChange={(e) => setInput(e.target.value)}
          placeholder="Ask Genie: e.g. 'Spicy veg under ₹300 arriving in 30 mins'"
          className="flex-1 px-4 py-2.5 text-sm border border-stone-200 rounded-xl focus:outline-none focus:ring-2 focus:ring-[#3B1F5E] disabled:bg-stone-50"
        />
        <button
          type="submit"
          disabled={sending || !input.trim()}
          className="px-4 py-2.5 rounded-xl bg-[#E85D2A] hover:bg-[#d14e1f] text-white font-semibold text-sm flex items-center gap-1.5 transition disabled:opacity-50"
        >
          <Send className="w-4 h-4" />
          <span className="hidden sm:inline">Send</span>
        </button>
      </form>
    </div>
  );
};
