"use client";

import {
  FormEvent,
  useCallback,
  useEffect,
  useMemo,
  useRef,
  useState,
} from "react";
import {
  ResponsiveContainer,
  LineChart,
  Line,
  BarChart,
  Bar,
  PieChart,
  Pie,
  Cell,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  Legend,
} from "recharts";

/* ------------------------------------------------------------------ */
/*  Types                                                              */
/* ------------------------------------------------------------------ */

type EventEnvelope = {
  event:
    | "sensor"
    | "plan"
    | "tool_result"
    | "chart"
    | "explain"
    | "turn_completed";
  stage?: string;
  payload: Record<string, unknown>;
  trace_id: string;
  session_id: string;
  seq: number;
  ts: string;
};

type StreamEvent = { rawEvent: string; data: EventEnvelope | unknown };

type ChatMessage = {
  id: string;
  role: "user" | "assistant";
  text: string;
  events: StreamEvent[];
  loading: boolean;
  ts: number;
};

type Session = {
  id: string;
  title: string;
  messages: ChatMessage[];
  createdAt: string;
  updatedAt: string;
};

/* ------------------------------------------------------------------ */
/*  Preset quick prompts                                               */
/* ------------------------------------------------------------------ */

const PRESETS = [
  { icon: "📊", label: "支付成功率趋势", q: "最近 7 天支付成功率趋势如何？" },
  { icon: "💰", label: "交易金额统计", q: "本周各通道交易金额汇总是多少？" },
  { icon: "🔍", label: "退款率分析", q: "近 30 天退款率最高的通道是哪个？" },
  { icon: "⚡", label: "异常检测", q: "昨天有没有交易量异常波动的通道？" },
];

const USER_ID = "demo_user";

/* ------------------------------------------------------------------ */
/*  API helpers                                                        */
/* ------------------------------------------------------------------ */

async function apiListSessions(): Promise<Session[]> {
  try {
    const res = await fetch(`/api/sessions?user_id=${USER_ID}`);
    if (!res.ok) return [];
    return res.json();
  } catch {
    return [];
  }
}

async function apiCreateSession(id: string, title: string): Promise<Session | null> {
  try {
    const res = await fetch("/api/sessions", {
      method: "POST",
      headers: { "content-type": "application/json" },
      body: JSON.stringify({ id, user_id: USER_ID, title }),
    });
    if (!res.ok) return null;
    return res.json();
  } catch {
    return null;
  }
}

async function apiUpdateSession(id: string, title: string, messages: ChatMessage[]): Promise<void> {
  try {
    await fetch(`/api/sessions/${id}`, {
      method: "PUT",
      headers: { "content-type": "application/json" },
      body: JSON.stringify({ title, messages }),
    });
  } catch { /* fire and forget */ }
}

async function apiDeleteSession(id: string): Promise<void> {
  try {
    await fetch(`/api/sessions/${id}`, { method: "DELETE" });
  } catch { /* fire and forget */ }
}

/* ------------------------------------------------------------------ */
/*  Helpers                                                            */
/* ------------------------------------------------------------------ */

function uid() {
  return Math.random().toString(36).slice(2, 10) + Date.now().toString(36);
}

function isEnvelope(data: unknown): data is EventEnvelope {
  if (!data || typeof data !== "object") return false;
  const obj = data as Record<string, unknown>;
  return (
    typeof obj.event === "string" &&
    typeof obj.trace_id === "string" &&
    typeof obj.seq === "number"
  );
}

function extractTitle(messages: ChatMessage[]): string {
  const first = messages.find((m) => m.role === "user");
  if (!first) return "新对话";
  const text = first.text.trim();
  return text.length > 20 ? text.slice(0, 20) + "…" : text;
}

function formatTime(ts: string): string {
  const d = new Date(ts);
  const now = new Date();
  const diffDays = Math.floor((now.getTime() - d.getTime()) / 86400000);
  if (diffDays === 0) return d.toLocaleTimeString("zh-CN", { hour: "2-digit", minute: "2-digit" });
  if (diffDays === 1) return "昨天";
  if (diffDays < 7) return `${diffDays} 天前`;
  return d.toLocaleDateString("zh-CN", { month: "short", day: "numeric" });
}

/* ------------------------------------------------------------------ */
/*  Main page                                                          */
/* ------------------------------------------------------------------ */

export default function Home() {
  const [sessions, setSessions] = useState<Session[]>([]);
  const [activeId, setActiveId] = useState<string | null>(null);
  const [sidebarOpen, setSidebarOpen] = useState(false);
  const [input, setInput] = useState("");
  const [streaming, setStreaming] = useState(false);
  const [loaded, setLoaded] = useState(false);

  const scrollRef = useRef<HTMLDivElement>(null);
  const inputRef = useRef<HTMLTextAreaElement>(null);
  const saveTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);

  const activeSession = sessions.find((s) => s.id === activeId) ?? null;
  const messages = activeSession?.messages ?? [];
  const isEmpty = messages.length === 0;

  useEffect(() => {
    apiListSessions().then((list) => {
      setSessions(list);
      setLoaded(true);
    });
  }, []);

  const scrollToBottom = useCallback(() => {
    requestAnimationFrame(() => {
      scrollRef.current?.scrollTo({
        top: scrollRef.current.scrollHeight,
        behavior: "smooth",
      });
    });
  }, []);

  useEffect(scrollToBottom, [messages, scrollToBottom]);

  /* ---------- Debounced save to backend ---------- */
  function debouncedSave(sessionId: string, title: string, msgs: ChatMessage[]) {
    if (saveTimerRef.current) clearTimeout(saveTimerRef.current);
    saveTimerRef.current = setTimeout(() => {
      apiUpdateSession(sessionId, title, msgs);
    }, 300);
  }

  /* ---------- Session management ---------- */

  async function createSession(): Promise<string> {
    const id = uid();
    const created = await apiCreateSession(id, "新对话");
    const newSession: Session = created ?? {
      id,
      title: "新对话",
      messages: [],
      createdAt: new Date().toISOString(),
      updatedAt: new Date().toISOString(),
    };
    setSessions((prev) => [newSession, ...prev]);
    setActiveId(id);
    return id;
  }

  function switchSession(id: string) {
    if (streaming) return;
    setActiveId(id);
  }

  async function deleteSession(id: string) {
    if (streaming) return;
    await apiDeleteSession(id);
    setSessions((prev) => prev.filter((s) => s.id !== id));
    if (activeId === id) {
      setSessions((prev) => {
        setActiveId(prev[0]?.id ?? null);
        return prev;
      });
    }
  }

  function updateSessionMessages(sessionId: string, msgs: ChatMessage[]) {
    const title = extractTitle(msgs);
    setSessions((prev) =>
      prev.map((s) =>
        s.id === sessionId
          ? { ...s, messages: msgs, title, updatedAt: new Date().toISOString() }
          : s,
      ),
    );
    debouncedSave(sessionId, title, msgs);
  }

  /* ---------- Auto-resize textarea ---------- */
  function handleInputChange(val: string) {
    setInput(val);
    if (inputRef.current) {
      inputRef.current.style.height = "auto";
      inputRef.current.style.height =
        Math.min(inputRef.current.scrollHeight, 160) + "px";
    }
  }

  /* ---------- Send message & SSE ---------- */
  async function send(question: string) {
    if (!question.trim() || streaming) return;

    let sid = activeId;
    if (!sid) {
      sid = await createSession();
    }

    const currentSession = sessions.find((s) => s.id === sid) ?? {
      id: sid,
      title: "新对话",
      messages: [] as ChatMessage[],
      createdAt: new Date().toISOString(),
      updatedAt: new Date().toISOString(),
    };

    const userMsg: ChatMessage = {
      id: uid(),
      role: "user",
      text: question.trim(),
      events: [],
      loading: false,
      ts: Date.now(),
    };
    const assistantMsg: ChatMessage = {
      id: uid(),
      role: "assistant",
      text: "",
      events: [],
      loading: true,
      ts: Date.now(),
    };

    const newMsgs = [...currentSession.messages, userMsg, assistantMsg];
    updateSessionMessages(sid, newMsgs);
    setInput("");
    if (inputRef.current) inputRef.current.style.height = "auto";
    setStreaming(true);

    try {
      const res = await fetch("/api/chat/stream", {
        method: "POST",
        headers: { "content-type": "application/json" },
        body: JSON.stringify({
          question: question.trim(),
          level: "high",
          role: "operator",
          user_id: USER_ID,
        }),
      });

      if (!res.body) {
        finishAssistant(sid, assistantMsg.id, newMsgs, "服务暂不可用，请稍后重试。", []);
        return;
      }

      const reader = res.body.getReader();
      const decoder = new TextDecoder();
      let buffer = "";
      let currentEvent = "message";
      const collected: StreamEvent[] = [];

      while (true) {
        const { done, value } = await reader.read();
        if (done) break;

        buffer += decoder.decode(value, { stream: true });
        const chunks = buffer.split("\n\n");
        buffer = chunks.pop() ?? "";

        for (const chunk of chunks) {
          const lines = chunk.split("\n");
          let dataLine = "";
          for (const line of lines) {
            if (line.startsWith("event:"))
              currentEvent = line.replace("event:", "").trim();
            if (line.startsWith("data:"))
              dataLine = line.replace("data:", "").trim();
          }
          if (!dataLine) continue;
          let parsed: unknown;
          try {
            parsed = JSON.parse(dataLine);
          } catch {
            parsed = dataLine;
          }
          const evt: StreamEvent = { rawEvent: currentEvent, data: parsed };
          collected.push(evt);

          const updatedMsgs = newMsgs.map((m) =>
            m.id === assistantMsg.id
              ? { ...m, events: [...collected], loading: true }
              : m,
          );
          setSessions((prev) =>
            prev.map((s) =>
              s.id === sid ? { ...s, messages: updatedMsgs } : s,
            ),
          );
        }
      }

      const explainText = collected
        .map((e) =>
          isEnvelope(e.data) && e.data.event === "explain"
            ? String(e.data.payload?.text ?? "")
            : "",
        )
        .filter(Boolean)
        .join("\n");

      finishAssistant(
        sid,
        assistantMsg.id,
        newMsgs,
        explainText || "分析完成，请查看下方结果。",
        collected,
      );
    } catch {
      finishAssistant(sid, assistantMsg.id, newMsgs, "网络错误，请检查后端服务是否启动。", []);
    }
  }

  function finishAssistant(
    sessionId: string,
    msgId: string,
    baseMsgs: ChatMessage[],
    text: string,
    events: StreamEvent[],
  ) {
    const finalMsgs = baseMsgs.map((m) =>
      m.id === msgId ? { ...m, text, events, loading: false } : m,
    );
    updateSessionMessages(sessionId, finalMsgs);
    setStreaming(false);
  }

  function handleSubmit(e: FormEvent) {
    e.preventDefault();
    send(input);
  }

  function handleKeyDown(e: React.KeyboardEvent) {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      send(input);
    }
  }

  async function handleNewChat() {
    if (streaming) return;
    if (!activeSession || activeSession.messages.length === 0) {
      setSidebarOpen(false);
      return;
    }
    await createSession();
    setSidebarOpen(false);
  }

  /* ---------------------------------------------------------------- */
  /*  Render                                                           */
  /* ---------------------------------------------------------------- */
  return (
    <div className="flex h-full bg-[var(--color-background)]">
      {/* Sidebar */}
      <aside
        className={`flex flex-col border-r border-[var(--color-border)] bg-[var(--color-surface)] transition-all duration-200 ${
          sidebarOpen ? "w-64" : "w-0 overflow-hidden"
        }`}
      >
        <div className="flex items-center gap-2 p-3">
          <button
            onClick={handleNewChat}
            className="flex flex-1 items-center gap-2 rounded-lg border border-[var(--color-border)] px-3 py-2.5 text-sm font-medium text-[var(--color-foreground)] transition-colors hover:bg-[var(--color-surface-hover)]"
          >
            <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
              <line x1="12" y1="5" x2="12" y2="19" />
              <line x1="5" y1="12" x2="19" y2="12" />
            </svg>
            新对话
          </button>
        </div>

        <div className="flex-1 overflow-y-auto px-2 pb-3">
          {!loaded ? (
            <div className="space-y-2 px-2 py-4">
              {[1, 2, 3].map((i) => (
                <div key={i} className="h-10 rounded-lg animate-shimmer" />
              ))}
            </div>
          ) : sessions.length === 0 ? (
            <p className="px-3 py-6 text-center text-xs text-[var(--color-muted-light)]">
              暂无历史记录
            </p>
          ) : (
            <SessionList
              sessions={sessions}
              activeId={activeId}
              onSwitch={switchSession}
              onDelete={deleteSession}
            />
          )}
        </div>

        <div className="border-t border-[var(--color-border)] px-3 py-2.5">
          <div className="flex items-center gap-2 text-xs text-[var(--color-muted-light)]">
            <span className="h-2 w-2 rounded-full bg-[var(--color-success)]" />
            {USER_ID} · high 权限
          </div>
        </div>
      </aside>

      {/* Main content */}
      <div className="flex flex-1 flex-col">
        <header className="flex items-center gap-3 border-b border-[var(--color-border)] bg-[var(--color-surface)] px-4 py-3">
          <button
            onClick={() => setSidebarOpen(!sidebarOpen)}
            className="flex h-8 w-8 items-center justify-center rounded-lg text-[var(--color-muted)] transition-colors hover:bg-[var(--color-surface-hover)] hover:text-[var(--color-foreground)]"
          >
            <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
              <rect x="3" y="3" width="18" height="18" rx="2" ry="2" />
              <line x1="9" y1="3" x2="9" y2="21" />
            </svg>
          </button>
          <div className="flex h-7 w-7 items-center justify-center rounded-lg bg-[var(--color-primary)] text-xs text-white font-bold">
            P
          </div>
          <div className="flex-1">
            <h1 className="text-sm font-semibold text-[var(--color-foreground)]">PayInsight</h1>
            <p className="text-xs text-[var(--color-muted)]">智能支付数据分析助手</p>
          </div>
          {activeSession && (
            <span className="text-xs text-[var(--color-muted-light)]">
              {activeSession.messages.filter((m) => m.role === "user").length} 条对话
            </span>
          )}
        </header>

        <div ref={scrollRef} className="flex-1 overflow-y-auto">
          {!activeSession || isEmpty ? (
            <WelcomeScreen onSelect={send} disabled={streaming} />
          ) : (
            <div className="mx-auto max-w-3xl px-4 py-6 space-y-1">
              {messages.map((msg) =>
                msg.role === "user" ? (
                  <UserBubble key={msg.id} text={msg.text} />
                ) : (
                  <AssistantBubble key={msg.id} msg={msg} />
                ),
              )}
            </div>
          )}
        </div>

        <div className="border-t border-[var(--color-border)] bg-[var(--color-surface)]">
          <form
            onSubmit={handleSubmit}
            className="mx-auto flex max-w-3xl items-end gap-3 px-4 py-3"
          >
            <div className="relative flex-1">
              <textarea
                ref={inputRef}
                rows={1}
                value={input}
                onChange={(e) => handleInputChange(e.target.value)}
                onKeyDown={handleKeyDown}
                placeholder="输入你的支付数据问题…"
                disabled={streaming}
                className="w-full resize-none rounded-xl border border-[var(--color-border)] bg-[var(--color-background)] px-4 py-3 pr-12 text-sm leading-relaxed outline-none transition-colors placeholder:text-[var(--color-muted-light)] focus:border-[var(--color-primary)] disabled:opacity-50"
              />
            </div>
            <button
              type="submit"
              disabled={streaming || !input.trim()}
              className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-[var(--color-primary)] text-white transition-all hover:bg-[var(--color-primary-dark)] active:scale-95 disabled:opacity-40 disabled:hover:bg-[var(--color-primary)]"
            >
              <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
                <line x1="22" y1="2" x2="11" y2="13" />
                <polygon points="22 2 15 22 11 13 2 9 22 2" />
              </svg>
            </button>
          </form>
          <p className="pb-2 text-center text-xs text-[var(--color-muted-light)]">
            PayInsight 可能会产生不准确的信息，请以实际数据为准
          </p>
        </div>
      </div>
    </div>
  );
}

/* ------------------------------------------------------------------ */
/*  Session list                                                       */
/* ------------------------------------------------------------------ */

function SessionList({
  sessions,
  activeId,
  onSwitch,
  onDelete,
}: {
  sessions: Session[];
  activeId: string | null;
  onSwitch: (id: string) => void;
  onDelete: (id: string) => void;
}) {
  const grouped = useMemo(() => {
    const now = Date.now();
    const today: Session[] = [];
    const yesterday: Session[] = [];
    const week: Session[] = [];
    const older: Session[] = [];

    for (const s of sessions) {
      const diff = now - new Date(s.updatedAt).getTime();
      if (diff < 86400000) today.push(s);
      else if (diff < 172800000) yesterday.push(s);
      else if (diff < 604800000) week.push(s);
      else older.push(s);
    }
    const groups: { label: string; items: Session[] }[] = [];
    if (today.length) groups.push({ label: "今天", items: today });
    if (yesterday.length) groups.push({ label: "昨天", items: yesterday });
    if (week.length) groups.push({ label: "近 7 天", items: week });
    if (older.length) groups.push({ label: "更早", items: older });
    return groups;
  }, [sessions]);

  return (
    <div className="space-y-4">
      {grouped.map((g) => (
        <div key={g.label}>
          <p className="mb-1 px-2 text-xs font-medium text-[var(--color-muted-light)]">
            {g.label}
          </p>
          <div className="space-y-0.5">
            {g.items.map((s) => (
              <SessionItem
                key={s.id}
                session={s}
                active={s.id === activeId}
                onSwitch={onSwitch}
                onDelete={onDelete}
              />
            ))}
          </div>
        </div>
      ))}
    </div>
  );
}

function SessionItem({
  session,
  active,
  onSwitch,
  onDelete,
}: {
  session: Session;
  active: boolean;
  onSwitch: (id: string) => void;
  onDelete: (id: string) => void;
}) {
  const [hovering, setHovering] = useState(false);

  return (
    <div
      onClick={() => onSwitch(session.id)}
      onMouseEnter={() => setHovering(true)}
      onMouseLeave={() => setHovering(false)}
      className={`group relative flex cursor-pointer items-center gap-2 rounded-lg px-3 py-2.5 text-sm transition-colors ${
        active
          ? "bg-[var(--color-primary-light)] text-[var(--color-primary)]"
          : "text-[var(--color-foreground)] hover:bg-[var(--color-surface-hover)]"
      }`}
    >
      <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" className="shrink-0 opacity-50">
        <path d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z" />
      </svg>
      <span className="flex-1 truncate">{session.title}</span>
      {hovering && (
        <button
          onClick={(e) => {
            e.stopPropagation();
            onDelete(session.id);
          }}
          className="flex h-5 w-5 items-center justify-center rounded text-[var(--color-muted)] transition-colors hover:bg-[var(--color-danger)] hover:text-white"
        >
          <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
            <polyline points="3 6 5 6 21 6" />
            <path d="M19 6v14a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V6m3 0V4a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2" />
          </svg>
        </button>
      )}
      {!hovering && (
        <span className="text-xs text-[var(--color-muted-light)]">
          {formatTime(session.updatedAt)}
        </span>
      )}
    </div>
  );
}

/* ------------------------------------------------------------------ */
/*  Welcome screen                                                     */
/* ------------------------------------------------------------------ */

function WelcomeScreen({
  onSelect,
  disabled,
}: {
  onSelect: (q: string) => void;
  disabled: boolean;
}) {
  return (
    <div className="flex h-full flex-col items-center justify-center px-4">
      <div className="mb-6 flex h-16 w-16 items-center justify-center rounded-2xl bg-gradient-to-br from-[var(--color-primary)] to-[var(--color-accent)] text-2xl text-white shadow-lg">
        📈
      </div>
      <h2 className="text-xl font-semibold text-[var(--color-foreground)]">
        你好，我是 PayInsight
      </h2>
      <p className="mt-2 text-sm text-[var(--color-muted)]">
        用自然语言查询支付数据，获取即时分析与洞察
      </p>
      <div className="mt-8 grid w-full max-w-xl grid-cols-2 gap-3">
        {PRESETS.map((p) => (
          <button
            key={p.q}
            onClick={() => onSelect(p.q)}
            disabled={disabled}
            className="group flex items-start gap-3 rounded-xl border border-[var(--color-border)] bg-[var(--color-surface)] p-4 text-left transition-all hover:border-[var(--color-primary)] hover:shadow-md active:scale-[0.98] disabled:opacity-50"
          >
            <span className="text-lg">{p.icon}</span>
            <div>
              <div className="text-sm font-medium text-[var(--color-foreground)] group-hover:text-[var(--color-primary)]">
                {p.label}
              </div>
              <div className="mt-0.5 text-xs text-[var(--color-muted)]">
                {p.q}
              </div>
            </div>
          </button>
        ))}
      </div>
    </div>
  );
}

/* ------------------------------------------------------------------ */
/*  User bubble                                                        */
/* ------------------------------------------------------------------ */

function UserBubble({ text }: { text: string }) {
  return (
    <div className="flex justify-end py-2 animate-fade-in">
      <div className="max-w-[75%] rounded-2xl rounded-br-md bg-[var(--color-user-bubble)] px-4 py-2.5 text-sm leading-relaxed text-white shadow-sm">
        {text}
      </div>
    </div>
  );
}

/* ------------------------------------------------------------------ */
/*  Assistant bubble                                                   */
/* ------------------------------------------------------------------ */

function AssistantBubble({ msg }: { msg: ChatMessage }) {
  const parsed = useMemo(
    () =>
      msg.events
        .map((e) => (isEnvelope(e.data) ? e.data : null))
        .filter(Boolean) as EventEnvelope[],
    [msg.events],
  );

  const stages = useMemo(() => {
    const result: {
      plan?: EventEnvelope;
      sensors: EventEnvelope[];
      toolResult?: EventEnvelope;
      chart?: EventEnvelope;
      explain?: EventEnvelope;
    } = { sensors: [] };
    for (const e of parsed) {
      if (e.event === "plan") result.plan = e;
      else if (e.event === "sensor") result.sensors.push(e);
      else if (e.event === "tool_result") result.toolResult = e;
      else if (e.event === "chart") result.chart = e;
      else if (e.event === "explain") result.explain = e;
    }
    return result;
  }, [parsed]);

  const chartSpec = stages.chart?.payload?.spec as
    | { type?: string; payload?: Record<string, unknown> }
    | undefined;

  return (
    <div className="py-2 animate-fade-in">
      <div className="flex items-start gap-3">
        <div className="mt-0.5 flex h-7 w-7 shrink-0 items-center justify-center rounded-lg bg-gradient-to-br from-[var(--color-primary)] to-[var(--color-accent)] text-xs text-white font-bold">
          P
        </div>
        <div className="min-w-0 flex-1 space-y-3">
          {msg.loading && !stages.explain && (
            <div className="flex items-center gap-2 text-sm text-[var(--color-muted)]">
              <ThinkingDots />
              <span>{getLoadingLabel(stages)}</span>
            </div>
          )}
          {stages.sensors.length > 0 && (
            <PipelineSteps sensors={stages.sensors} plan={stages.plan} />
          )}
          {chartSpec && <ChartRenderer spec={chartSpec} />}
          {stages.explain && (
            <div className="rounded-xl bg-[var(--color-surface)] border border-[var(--color-border)] px-4 py-3 text-sm leading-relaxed text-[var(--color-foreground)] shadow-sm">
              {String(stages.explain.payload?.text ?? "")}
            </div>
          )}
          {!msg.loading && msg.events.length > 0 && (
            <details className="group">
              <summary className="cursor-pointer text-xs text-[var(--color-muted-light)] hover:text-[var(--color-muted)] transition-colors">
                查看原始事件 ({msg.events.length})
              </summary>
              <pre className="mt-2 max-h-60 overflow-auto rounded-lg bg-[var(--color-background)] border border-[var(--color-border-light)] p-3 text-xs text-[var(--color-muted)] font-mono">
                {JSON.stringify(msg.events, null, 2)}
              </pre>
            </details>
          )}
        </div>
      </div>
    </div>
  );
}

/* ------------------------------------------------------------------ */
/*  Pipeline steps                                                     */
/* ------------------------------------------------------------------ */

function PipelineSteps({ sensors, plan }: { sensors: EventEnvelope[]; plan?: EventEnvelope }) {
  const stageLabels: Record<string, string> = {
    prompt_guard: "提示词安全检查",
    ambiguity_guard: "问题清晰度检查",
    entity_guard: "实体校验",
    retrieval_context: "知识库检索",
    gate1_intent_permission: "意图权限校验",
    sql_plan: "SQL 生成",
    gate2_sql_ast: "SQL 安全审查",
    gate3_result_masking: "结果脱敏",
  };

  return (
    <div className="flex flex-wrap gap-1.5">
      {plan && (
        <span className="inline-flex items-center gap-1 rounded-full bg-[var(--color-primary-light)] px-2.5 py-0.5 text-xs font-medium text-[var(--color-primary)]">
          <span className="h-1.5 w-1.5 rounded-full bg-[var(--color-primary)]" />
          {String(plan.payload?.intent ?? "分析计划")}
        </span>
      )}
      {sensors.map((s, i) => {
        const passed = s.payload?.result === "pass";
        const label = stageLabels[s.stage ?? ""] ?? s.stage ?? "检查";
        return (
          <span
            key={i}
            className={`inline-flex items-center gap-1 rounded-full px-2.5 py-0.5 text-xs font-medium ${
              passed ? "bg-emerald-50 text-emerald-700" : "bg-amber-50 text-amber-700"
            }`}
          >
            <span className={`h-1.5 w-1.5 rounded-full ${passed ? "bg-emerald-500" : "bg-amber-500"}`} />
            {label}
          </span>
        );
      })}
    </div>
  );
}

/* ------------------------------------------------------------------ */
/*  Loading helpers                                                    */
/* ------------------------------------------------------------------ */

function getLoadingLabel(stages: {
  plan?: EventEnvelope;
  sensors: EventEnvelope[];
  toolResult?: EventEnvelope;
  chart?: EventEnvelope;
}) {
  if (stages.chart) return "正在生成结论…";
  if (stages.toolResult) return "正在渲染图表…";
  if (stages.sensors.length > 2) return "正在查询数据…";
  if (stages.plan) return "正在执行分析计划…";
  if (stages.sensors.length > 0) return "正在校验权限…";
  return "正在思考…";
}

function ThinkingDots() {
  return (
    <span className="inline-flex gap-0.5">
      <span className="h-1.5 w-1.5 rounded-full bg-[var(--color-primary)] animate-pulse-dot" style={{ animationDelay: "0s" }} />
      <span className="h-1.5 w-1.5 rounded-full bg-[var(--color-primary)] animate-pulse-dot" style={{ animationDelay: "0.2s" }} />
      <span className="h-1.5 w-1.5 rounded-full bg-[var(--color-primary)] animate-pulse-dot" style={{ animationDelay: "0.4s" }} />
    </span>
  );
}

/* ------------------------------------------------------------------ */
/*  Chart / Table / Metric card                                        */
/* ------------------------------------------------------------------ */

function ChartRenderer({ spec }: { spec: { type?: string; payload?: Record<string, unknown> } }) {
  if (spec.type === "metric_card") return <MetricCard spec={spec} />;
  if (spec.type === "line") return <LineChartCard spec={spec} />;
  if (spec.type === "bar") return <BarChartCard spec={spec} />;
  if (spec.type === "pie") return <PieChartCard spec={spec} />;
  if (spec.type === "table") return <DataTable spec={spec} />;
  return (
    <div className="rounded-xl border border-[var(--color-border)] bg-[var(--color-surface)] p-4 text-sm text-[var(--color-muted)]">
      暂不支持图表类型: {spec.type}
    </div>
  );
}

const CHART_COLORS = ["#6366f1", "#f59e0b", "#10b981", "#ef4444", "#8b5cf6", "#06b6d4", "#ec4899", "#14b8a6"];

function LineChartCard({ spec }: { spec: { type?: string; payload?: Record<string, unknown> } }) {
  const data = (spec.payload?.data as Record<string, unknown>[]) ?? [];
  const xKey = String(spec.payload?.xKey ?? "");
  const yKeys = (spec.payload?.yKeys as string[]) ?? [];
  const title = String(spec.payload?.title ?? "");
  return (
    <div className="rounded-xl border border-[var(--color-border)] bg-[var(--color-surface)] p-5 shadow-sm">
      {title && <h3 className="mb-3 text-sm font-semibold text-[var(--color-foreground)]">{title}</h3>}
      <ResponsiveContainer width="100%" height={280}>
        <LineChart data={data} margin={{ top: 5, right: 20, bottom: 5, left: 0 }}>
          <CartesianGrid strokeDasharray="3 3" stroke="var(--color-border-light)" />
          <XAxis dataKey={xKey} tick={{ fontSize: 12 }} stroke="var(--color-muted)" />
          <YAxis tick={{ fontSize: 12 }} stroke="var(--color-muted)" />
          <Tooltip contentStyle={{ borderRadius: 8, fontSize: 13 }} />
          <Legend />
          {yKeys.map((k, i) => (
            <Line key={k} type="monotone" dataKey={k} stroke={CHART_COLORS[i % CHART_COLORS.length]} strokeWidth={2} dot={{ r: 3 }} activeDot={{ r: 5 }} />
          ))}
        </LineChart>
      </ResponsiveContainer>
    </div>
  );
}

function BarChartCard({ spec }: { spec: { type?: string; payload?: Record<string, unknown> } }) {
  const data = (spec.payload?.data as Record<string, unknown>[]) ?? [];
  const xKey = String(spec.payload?.xKey ?? "");
  const yKeys = (spec.payload?.yKeys as string[]) ?? [];
  const title = String(spec.payload?.title ?? "");
  return (
    <div className="rounded-xl border border-[var(--color-border)] bg-[var(--color-surface)] p-5 shadow-sm">
      {title && <h3 className="mb-3 text-sm font-semibold text-[var(--color-foreground)]">{title}</h3>}
      <ResponsiveContainer width="100%" height={280}>
        <BarChart data={data} margin={{ top: 5, right: 20, bottom: 5, left: 0 }}>
          <CartesianGrid strokeDasharray="3 3" stroke="var(--color-border-light)" />
          <XAxis dataKey={xKey} tick={{ fontSize: 12 }} stroke="var(--color-muted)" />
          <YAxis tick={{ fontSize: 12 }} stroke="var(--color-muted)" />
          <Tooltip contentStyle={{ borderRadius: 8, fontSize: 13 }} />
          <Legend />
          {yKeys.map((k, i) => (
            <Bar key={k} dataKey={k} fill={CHART_COLORS[i % CHART_COLORS.length]} radius={[4, 4, 0, 0]} />
          ))}
        </BarChart>
      </ResponsiveContainer>
    </div>
  );
}

function PieChartCard({ spec }: { spec: { type?: string; payload?: Record<string, unknown> } }) {
  const data = (spec.payload?.data as Record<string, unknown>[]) ?? [];
  const nameKey = String(spec.payload?.nameKey ?? "name");
  const valueKey = String(spec.payload?.valueKey ?? "value");
  const title = String(spec.payload?.title ?? "");
  return (
    <div className="rounded-xl border border-[var(--color-border)] bg-[var(--color-surface)] p-5 shadow-sm">
      {title && <h3 className="mb-3 text-sm font-semibold text-[var(--color-foreground)]">{title}</h3>}
      <ResponsiveContainer width="100%" height={280}>
        <PieChart>
          <Pie data={data} dataKey={valueKey} nameKey={nameKey} cx="50%" cy="50%" outerRadius={100} label={({ name, percent }: { name: string; percent: number }) => `${name} ${(percent * 100).toFixed(1)}%`}>
            {data.map((_, i) => (
              <Cell key={i} fill={CHART_COLORS[i % CHART_COLORS.length]} />
            ))}
          </Pie>
          <Tooltip contentStyle={{ borderRadius: 8, fontSize: 13 }} />
          <Legend />
        </PieChart>
      </ResponsiveContainer>
    </div>
  );
}

function MetricCard({ spec }: { spec: { type?: string; payload?: Record<string, unknown> } }) {
  const title = String(spec.payload?.title ?? "指标");
  const value = String(spec.payload?.value ?? "-");
  const source = String(spec.payload?.source ?? "");
  return (
    <div className="inline-flex min-w-64 flex-col rounded-xl border border-[var(--color-border)] bg-gradient-to-br from-[var(--color-surface)] to-[var(--color-primary-light)] p-5 shadow-sm">
      <span className="text-xs font-medium uppercase tracking-wider text-[var(--color-muted)]">{title}</span>
      <span className="mt-2 text-3xl font-bold text-[var(--color-foreground)]">{value}</span>
      {source && <span className="mt-2 text-xs text-[var(--color-muted-light)]">数据来源: {source}</span>}
    </div>
  );
}

function DataTable({ spec }: { spec: { type?: string; payload?: Record<string, unknown> } }) {
  const rows = (spec.payload?.rows as Array<Record<string, unknown>> | undefined) ?? [];
  if (!rows.length) {
    return (
      <div className="rounded-xl border border-[var(--color-border)] bg-[var(--color-surface)] p-4 text-sm text-[var(--color-muted)]">
        查询结果为空
      </div>
    );
  }
  const columns = Object.keys(rows[0]);
  return (
    <div className="overflow-hidden rounded-xl border border-[var(--color-border)] bg-[var(--color-surface)] shadow-sm">
      <div className="overflow-x-auto">
        <table className="min-w-full text-left text-sm">
          <thead>
            <tr className="bg-[var(--color-background)]">
              {columns.map((col) => (
                <th key={col} className="whitespace-nowrap px-4 py-2.5 text-xs font-semibold uppercase tracking-wider text-[var(--color-muted)]">{col}</th>
              ))}
            </tr>
          </thead>
          <tbody className="divide-y divide-[var(--color-border-light)]">
            {rows.map((row, i) => (
              <tr key={i} className="transition-colors hover:bg-[var(--color-surface-hover)]">
                {columns.map((col) => (
                  <td key={col} className="whitespace-nowrap px-4 py-2.5 text-[var(--color-foreground)]">{String(row[col] ?? "")}</td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
