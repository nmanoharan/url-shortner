"use client";

import { FormEvent, useEffect, useMemo, useState } from "react";

type Visit = {
  id: string;
  timestamp: string;
  city: string;
  country: string;
  device: "Desktop" | "Mobile" | "Tablet";
  referrer: string;
};

type LinkRecord = {
  id: string;
  code: string;
  longUrl: string;
  title: string;
  createdAt: string;
  sourcePrompt: string;
  clicks: number;
  visits: Visit[];
  archived?: boolean;
};

type ToolTrace = {
  id: string;
  stage: "Reason" | "Act" | "Observe";
  label: string;
  detail: string;
  tone: "planner" | "tool" | "result" | "cache";
};

type Message = {
  id: string;
  role: "user" | "agent";
  text: string;
  meta?: string;
};

type CacheEntry = {
  id: string;
  fingerprint: string;
  prompt: string;
  response: string;
  createdAt: string;
  hits: number;
};

type ToolStatus = {
  name: string;
  description: string;
  transport: string;
  lastRun: string;
  calls: number;
};

const storageKeys = {
  links: "agentic-url-shortener:links",
  messages: "agentic-url-shortener:messages",
  cache: "agentic-url-shortener:cache",
  tools: "agentic-url-shortener:tools",
  cacheHits: "agentic-url-shortener:cache-hits",
};

const demoVisits: Visit[] = [
  {
    id: "visit-1",
    timestamp: "2026-07-24T14:12:00.000Z",
    city: "Austin",
    country: "US",
    device: "Mobile",
    referrer: "newsletter",
  },
  {
    id: "visit-2",
    timestamp: "2026-07-24T15:36:00.000Z",
    city: "Chicago",
    country: "US",
    device: "Desktop",
    referrer: "direct",
  },
  {
    id: "visit-3",
    timestamp: "2026-07-24T16:09:00.000Z",
    city: "Toronto",
    country: "CA",
    device: "Tablet",
    referrer: "social",
  },
];

const initialLinks: LinkRecord[] = [
  {
    id: "link-brief",
    code: "agent-brief",
    longUrl: "https://docs.langchain.com/oss/python/langchain/mcp",
    title: "LangChain MCP docs",
    createdAt: "2026-07-24T13:00:00.000Z",
    sourcePrompt: "Shorten the LangChain MCP docs as agent-brief",
    clicks: 12,
    visits: demoVisits,
  },
  {
    id: "link-rubric",
    code: "rubric-42",
    longUrl: "https://realpython.com/build-a-python-url-shortener-with-fastapi/",
    title: "FastAPI URL shortener reference",
    createdAt: "2026-07-24T13:20:00.000Z",
    sourcePrompt: "Create a short link for the FastAPI URL shortener guide",
    clicks: 7,
    visits: demoVisits.slice(0, 2),
  },
];

const initialMessages: Message[] = [
  {
    id: "system-ready",
    role: "agent",
    text: "MCP URLShortenerServer connected. Tools available: shorten_url, lookup_url, get_url_analytics, simulate_redirect.",
    meta: "system",
  },
];

const initialTools: ToolStatus[] = [
  {
    name: "semantic_cache_lookup",
    description: "Checks whether a natural-language request is close to a prior command.",
    transport: "LangChain cache",
    lastRun: "standby",
    calls: 0,
  },
  {
    name: "shorten_url",
    description: "Generates or reuses a compact code and stores the destination.",
    transport: "MCP tool",
    lastRun: "standby",
    calls: 0,
  },
  {
    name: "lookup_url",
    description: "Expands a short code back into the destination URL.",
    transport: "MCP tool",
    lastRun: "standby",
    calls: 0,
  },
  {
    name: "get_url_analytics",
    description: "Reads click totals, device split, referrers, and recent visits.",
    transport: "MCP tool",
    lastRun: "standby",
    calls: 0,
  },
  {
    name: "simulate_redirect",
    description: "Records a click event for local redirect testing.",
    transport: "FastAPI route",
    lastRun: "standby",
    calls: 0,
  },
];

const examplePrompts = [
  "Shorten https://openai.com as launch-lab",
  "Check analytics for agent-brief",
  "Where does rubric-42 go?",
  "Simulate 3 clicks for launch-lab",
];

const cityPool = [
  ["Seattle", "US", "direct"],
  ["Bangalore", "IN", "search"],
  ["London", "GB", "social"],
  ["Berlin", "DE", "newsletter"],
  ["Mexico City", "MX", "qr-scan"],
] as const;

const devices: Visit["device"][] = ["Desktop", "Mobile", "Tablet"];

function nowLabel() {
  return new Date().toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
}

function stableId(prefix: string) {
  return `${prefix}-${Math.random().toString(36).slice(2, 9)}`;
}

function hashString(value: string) {
  let hash = 2166136261;
  for (let index = 0; index < value.length; index += 1) {
    hash ^= value.charCodeAt(index);
    hash = Math.imul(hash, 16777619);
  }
  return (hash >>> 0).toString(36);
}

function normalizePrompt(value: string) {
  return value
    .toLowerCase()
    .replace(/https?:\/\/\S+/g, "url")
    .replace(/[^a-z0-9\s-]/g, " ")
    .replace(/\b(please|can|you|for|me|the|a|an|this|that|to)\b/g, " ")
    .replace(/\s+/g, " ")
    .trim();
}

function semanticScore(a: string, b: string) {
  const first = new Set(normalizePrompt(a).split(" ").filter(Boolean));
  const second = new Set(normalizePrompt(b).split(" ").filter(Boolean));
  if (!first.size || !second.size) return 0;
  const overlap = [...first].filter((word) => second.has(word)).length;
  const union = new Set([...first, ...second]).size;
  return overlap / union;
}

function extractUrl(prompt: string) {
  const match = prompt.match(/https?:\/\/[^\s"'<>]+/i) ?? prompt.match(/\b(?:[\w-]+\.)+[a-z]{2,}(?:\/[^\s"'<>]*)?/i);
  if (!match) return null;
  const raw = match[0].replace(/[),.;]+$/, "");
  return raw.startsWith("http") ? raw : `https://${raw}`;
}

function extractAlias(prompt: string) {
  const patterns = [
    /\bas\s+([a-z0-9][a-z0-9-]{2,30})\b/i,
    /\balias\s+([a-z0-9][a-z0-9-]{2,30})\b/i,
    /\bname(?:d| it)?\s+([a-z0-9][a-z0-9-]{2,30})\b/i,
    /\bcode\s+([a-z0-9][a-z0-9-]{2,30})\b/i,
  ];
  for (const pattern of patterns) {
    const match = prompt.match(pattern);
    if (match?.[1]) return match[1].toLowerCase();
  }
  return null;
}

function extractCode(prompt: string, links: LinkRecord[]) {
  const sortedCodes = [...links].sort((a, b) => b.code.length - a.code.length);
  const lowerPrompt = prompt.toLowerCase();
  const exact = sortedCodes.find((link) => lowerPrompt.includes(link.code.toLowerCase()));
  if (exact) return exact.code;

  const quoted = prompt.match(/["']([a-z0-9][a-z0-9-]{2,30})["']/i);
  if (quoted?.[1]) return quoted[1].toLowerCase();

  const codePattern = prompt.match(/\b(?:code|for|url|link)\s+([a-z0-9][a-z0-9-]{2,30})\b/i);
  if (codePattern?.[1]) return codePattern[1].toLowerCase();

  return null;
}

function makeUniqueCode(requested: string | null, longUrl: string, links: LinkRecord[]) {
  const usedCodes = new Set(links.map((link) => link.code.toLowerCase()));
  const base = (requested || hashString(`${longUrl}-${Date.now()}`).slice(0, 7))
    .toLowerCase()
    .replace(/[^a-z0-9-]/g, "-")
    .replace(/-+/g, "-")
    .replace(/^-|-$/g, "")
    .slice(0, 32);

  let candidate = base || `lnk-${hashString(longUrl).slice(0, 5)}`;
  let suffix = 2;
  while (usedCodes.has(candidate)) {
    candidate = `${base.slice(0, 26)}-${suffix}`;
    suffix += 1;
  }
  return candidate;
}

function titleFromUrl(url: string) {
  try {
    const parsed = new URL(url);
    return parsed.hostname.replace(/^www\./, "");
  } catch {
    return "Untitled destination";
  }
}

function qrCells(code: string) {
  const hash = hashString(code).padEnd(32, "0");
  return Array.from({ length: 49 }, (_, index) => {
    const charCode = hash.charCodeAt(index % hash.length);
    const finder =
      (index < 14 && index % 7 < 2) ||
      (index % 7 > 4 && index < 14) ||
      (index > 34 && index % 7 < 2);
    return finder || (charCode + index) % 3 === 0;
  });
}

function trendData(links: LinkRecord[]): Array<[string, number]> {
  const buckets = new Map<string, number>();
  links.forEach((link) => {
    link.visits.forEach((visit) => {
      const hour = new Date(visit.timestamp).getUTCHours();
      const label = `${hour.toString().padStart(2, "0")}:00`;
      buckets.set(label, (buckets.get(label) || 0) + 1);
    });
  });
  const values = [...buckets.entries()].slice(-8);
  return values.length ? values : [["10:00", 2], ["12:00", 4], ["14:00", 3], ["16:00", 6]];
}

function currentOrigin() {
  return typeof window === "undefined" ? "http://localhost:3000" : window.location.origin;
}

function deviceBreakdown(link: LinkRecord | undefined) {
  const visits = link?.visits ?? [];
  const total = Math.max(visits.length, 1);
  return devices.map((device) => ({
    device,
    count: visits.filter((visit) => visit.device === device).length,
    width: `${Math.max(8, Math.round((visits.filter((visit) => visit.device === device).length / total) * 100))}%`,
  }));
}

export default function Home() {
  const [links, setLinks] = useState<LinkRecord[]>(initialLinks);
  const [messages, setMessages] = useState<Message[]>(initialMessages);
  const [cache, setCache] = useState<CacheEntry[]>([]);
  const [tools, setTools] = useState<ToolStatus[]>(initialTools);
  const [trace, setTrace] = useState<ToolTrace[]>([
    {
      id: "trace-seed-1",
      stage: "Reason",
      label: "Planner loaded assignment intent",
      detail: "Natural language commands will be routed to shortener, lookup, analytics, or redirect tools.",
      tone: "planner",
    },
    {
      id: "trace-seed-2",
      stage: "Observe",
      label: "SQLite-style store hydrated",
      detail: "Two demo records are available. New records persist locally in this browser.",
      tone: "result",
    },
  ]);
  const [prompt, setPrompt] = useState("");
  const [selectedCode, setSelectedCode] = useState(initialLinks[0].code);
  const [cacheHits, setCacheHits] = useState(0);
  const [hydrated, setHydrated] = useState(false);

  /* eslint-disable react-hooks/set-state-in-effect -- Client-only localStorage hydration happens after mount. */
  useEffect(() => {
    const savedLinks = window.localStorage.getItem(storageKeys.links);
    const savedMessages = window.localStorage.getItem(storageKeys.messages);
    const savedCache = window.localStorage.getItem(storageKeys.cache);
    const savedTools = window.localStorage.getItem(storageKeys.tools);
    const savedCacheHits = window.localStorage.getItem(storageKeys.cacheHits);

    if (savedLinks) setLinks(JSON.parse(savedLinks));
    if (savedMessages) setMessages(JSON.parse(savedMessages));
    if (savedCache) setCache(JSON.parse(savedCache));
    if (savedTools) setTools(JSON.parse(savedTools));
    if (savedCacheHits) setCacheHits(Number(savedCacheHits));
    setHydrated(true);
  }, []);
  /* eslint-enable react-hooks/set-state-in-effect */

  useEffect(() => {
    if (!hydrated) return;
    window.localStorage.setItem(storageKeys.links, JSON.stringify(links));
    window.localStorage.setItem(storageKeys.messages, JSON.stringify(messages.slice(-18)));
    window.localStorage.setItem(storageKeys.cache, JSON.stringify(cache.slice(-12)));
    window.localStorage.setItem(storageKeys.tools, JSON.stringify(tools));
    window.localStorage.setItem(storageKeys.cacheHits, String(cacheHits));
  }, [cache, cacheHits, hydrated, links, messages, tools]);

  const activeLinks = useMemo(() => links.filter((link) => !link.archived), [links]);
  const selectedLink = useMemo(
    () => activeLinks.find((link) => link.code === selectedCode) ?? activeLinks[0],
    [activeLinks, selectedCode],
  );
  const totalClicks = activeLinks.reduce((sum, link) => sum + link.clicks, 0);
  const topLink = [...activeLinks].sort((a, b) => b.clicks - a.clicks)[0];
  const trend = trendData(activeLinks);

  function bumpTool(name: string) {
    setTools((current) =>
      current.map((tool) =>
        tool.name === name
          ? { ...tool, calls: tool.calls + 1, lastRun: nowLabel() }
          : tool,
      ),
    );
  }

  function addTrace(nextTrace: Omit<ToolTrace, "id">[]) {
    setTrace(
      nextTrace.map((item) => ({
        ...item,
        id: stableId("trace"),
      })),
    );
  }

  function addVisit(link: LinkRecord, count = 1) {
    const newVisits = Array.from({ length: count }, (_, index) => {
      const [city, country, referrer] = cityPool[(Date.now() + index) % cityPool.length];
      return {
        id: stableId("visit"),
        timestamp: new Date(Date.now() - index * 60000).toISOString(),
        city,
        country,
        device: devices[(Date.now() + index) % devices.length],
        referrer,
      };
    });

    setLinks((current) =>
      current.map((item) =>
        item.id === link.id
          ? { ...item, clicks: item.clicks + count, visits: [...newVisits, ...item.visits].slice(0, 24) }
          : item,
      ),
    );
  }

  function cacheLookup(value: string) {
    if (!cache.length) return null;
    const url = extractUrl(value);
    const match = cache
      .map((entry) => ({ entry, score: semanticScore(value, entry.prompt) }))
      .sort((a, b) => b.score - a.score)[0];

    const shouldUse = match && match.score >= 0.74 && (!url || extractUrl(match.entry.prompt) === url);
    if (!shouldUse) return null;

    setCache((current) =>
      current.map((entry) =>
        entry.id === match.entry.id ? { ...entry, hits: entry.hits + 1 } : entry,
      ),
    );
    setCacheHits((count) => count + 1);
    bumpTool("semantic_cache_lookup");
    return match.entry.response;
  }

  function storeCache(value: string, response: string) {
    setCache((current) => [
      {
        id: stableId("cache"),
        fingerprint: normalizePrompt(value),
        prompt: value,
        response,
        createdAt: new Date().toISOString(),
        hits: 0,
      },
      ...current,
    ].slice(0, 12));
  }

  function runAgent(value: string) {
    const trimmed = value.trim();
    if (!trimmed) return;

    const cachedResponse = cacheLookup(trimmed);
    setMessages((current) => [
      ...current,
      { id: stableId("msg"), role: "user", text: trimmed },
    ]);

    if (cachedResponse) {
      setMessages((current) => [
        ...current,
        {
          id: stableId("msg"),
          role: "agent",
          text: cachedResponse,
          meta: "semantic cache hit",
        },
      ]);
      addTrace([
        {
          stage: "Reason",
          label: "Prompt matches cached intent",
          detail: normalizePrompt(trimmed) || "Similar request detected.",
          tone: "cache",
        },
        {
          stage: "Observe",
          label: "Returned cached answer",
          detail: cachedResponse,
          tone: "result",
        },
      ]);
      return;
    }

    const lower = trimmed.toLowerCase();
    const url = extractUrl(trimmed);
    const code = extractCode(trimmed, activeLinks);
    let response = "";
    let nextTrace: Omit<ToolTrace, "id">[] = [];

    if (url || /shorten|make|create|generate/.test(lower)) {
      if (!url) {
        response = "I need a destination URL before I can call shorten_url.";
        nextTrace = [
          {
            stage: "Reason",
            label: "Creation intent found",
            detail: "The prompt asked for a short link but did not include a valid destination URL.",
            tone: "planner",
          },
          {
            stage: "Observe",
            label: "Validation blocked tool call",
            detail: response,
            tone: "result",
          },
        ];
      } else {
        const existing = activeLinks.find((link) => link.longUrl === url);
        const alias = extractAlias(trimmed);
        const link =
          existing ??
          {
            id: stableId("link"),
            code: makeUniqueCode(alias, url, activeLinks),
            longUrl: url,
            title: titleFromUrl(url),
            createdAt: new Date().toISOString(),
            sourcePrompt: trimmed,
            clicks: 0,
            visits: [],
          };

        if (!existing) {
          setLinks((current) => [link, ...current]);
        }
        setSelectedCode(link.code);
        bumpTool("shorten_url");
        response = `${existing ? "Found existing" : "Created"} short link ${currentOrigin()}/r/${link.code} for ${link.longUrl}.`;
        nextTrace = [
          {
            stage: "Reason",
            label: "Planner selected creation route",
            detail: alias ? `Custom alias requested: ${alias}` : "No alias supplied; generated a stable compact code.",
            tone: "planner",
          },
          {
            stage: "Act",
            label: "shorten_url",
            detail: `save_to_database(code=${link.code}, long_url=${link.longUrl})`,
            tone: "tool",
          },
          {
            stage: "Observe",
            label: existing ? "Existing mapping reused" : "New mapping stored",
            detail: response,
            tone: "result",
          },
        ];
      }
    } else if (/analytics|stats|metric|click|traffic|performance/.test(lower)) {
      const target = activeLinks.find((link) => link.code === code) ?? selectedLink;
      if (!target) {
        response = "No link is available for analytics yet.";
      } else {
        bumpTool("get_url_analytics");
        const topDevice =
          deviceBreakdown(target).sort((a, b) => b.count - a.count)[0]?.device ?? "Desktop";
        response = `${target.code} has ${target.clicks} clicks, ${target.visits.length} tracked visits, top device ${topDevice}, and destination ${target.longUrl}.`;
      }
      nextTrace = [
        {
          stage: "Reason",
          label: "Planner selected analytics route",
          detail: code ? `The prompt named ${code}.` : "No code was named, so the selected link was used.",
          tone: "planner",
        },
        {
          stage: "Act",
          label: "get_url_analytics",
          detail: `read_metrics(short_code=${targetCode(activeLinks, code, selectedLink)})`,
          tone: "tool",
        },
        {
          stage: "Observe",
          label: "Metrics returned",
          detail: response,
          tone: "result",
        },
      ];
    } else if (/simulate|test|record/.test(lower) && /click|redirect/.test(lower)) {
      const target = activeLinks.find((link) => link.code === code) ?? selectedLink;
      const countMatch = trimmed.match(/\b(\d{1,2})\s+click/i);
      const count = Math.min(12, Math.max(1, Number(countMatch?.[1] || 1)));
      if (target) {
        addVisit(target, count);
        setSelectedCode(target.code);
        bumpTool("simulate_redirect");
        response = `Recorded ${count} simulated redirect${count > 1 ? "s" : ""} for ${target.code}.`;
      } else {
        response = "No link is available to simulate.";
      }
      nextTrace = [
        {
          stage: "Reason",
          label: "Planner selected redirect test",
          detail: "The request asked to simulate redirect traffic without leaving the app.",
          tone: "planner",
        },
        {
          stage: "Act",
          label: "simulate_redirect",
          detail: `increment_clicks(short_code=${target?.code ?? "none"}, count=${count})`,
          tone: "tool",
        },
        {
          stage: "Observe",
          label: "Telemetry updated",
          detail: response,
          tone: "result",
        },
      ];
    } else if (/lookup|expand|where|destination|resolve/.test(lower)) {
      const target = activeLinks.find((link) => link.code === code) ?? selectedLink;
      if (target) {
        setSelectedCode(target.code);
        bumpTool("lookup_url");
        response = `${target.code} resolves to ${target.longUrl}.`;
      } else {
        response = "I could not find that short code.";
      }
      nextTrace = [
        {
          stage: "Reason",
          label: "Planner selected lookup route",
          detail: code ? `Short code candidate: ${code}` : "No code named; selected link used.",
          tone: "planner",
        },
        {
          stage: "Act",
          label: "lookup_url",
          detail: `lookup_url(short_code=${target?.code ?? code ?? "none"})`,
          tone: "tool",
        },
        {
          stage: "Observe",
          label: "Destination returned",
          detail: response,
          tone: "result",
        },
      ];
    } else if (/delete|remove|archive/.test(lower)) {
      const target = activeLinks.find((link) => link.code === code);
      if (target) {
        setLinks((current) =>
          current.map((link) => (link.id === target.id ? { ...link, archived: true } : link)),
        );
        response = `Archived ${target.code}.`;
      } else {
        response = "I could not find a matching short code to archive.";
      }
      nextTrace = [
        {
          stage: "Reason",
          label: "Planner selected archive route",
          detail: "Archive requests are handled locally so old analytics can still be preserved.",
          tone: "planner",
        },
        {
          stage: "Act",
          label: "archive_url",
          detail: `soft_delete(short_code=${target?.code ?? code ?? "none"})`,
          tone: "tool",
        },
        {
          stage: "Observe",
          label: "Archive result",
          detail: response,
          tone: "result",
        },
      ];
    } else {
      response = `${activeLinks.length} active links are loaded. Ask me to shorten a URL, inspect analytics, resolve a code, or simulate redirect clicks.`;
      nextTrace = [
        {
          stage: "Reason",
          label: "Planner selected inventory summary",
          detail: "The command did not map to a specific tool, so the agent returned current operating context.",
          tone: "planner",
        },
        {
          stage: "Observe",
          label: "Summary returned",
          detail: response,
          tone: "result",
        },
      ];
    }

    addTrace(nextTrace);
    setMessages((current) => [
      ...current,
      {
        id: stableId("msg"),
        role: "agent",
        text: response,
        meta: nextTrace.find((item) => item.stage === "Act")?.label,
      },
    ]);
    storeCache(trimmed, response);
  }

  function targetCode(items: LinkRecord[], code: string | null, selected: LinkRecord | undefined) {
    return items.find((link) => link.code === code)?.code ?? selected?.code ?? "none";
  }

  function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    runAgent(prompt);
    setPrompt("");
  }

  function openDestination(link: LinkRecord) {
    addVisit(link);
    bumpTool("simulate_redirect");
    window.open(link.longUrl, "_blank", "noopener,noreferrer");
  }

  function copyShortUrl(code: string) {
    void navigator.clipboard?.writeText(`${currentOrigin()}/r/${code}`);
  }

  function resetWorkspace() {
    setLinks(initialLinks);
    setMessages(initialMessages);
    setCache([]);
    setTools(initialTools);
    setTrace([
      {
        id: "trace-reset-1",
        stage: "Observe",
        label: "Workspace reset",
        detail: "Demo records restored and semantic cache cleared.",
        tone: "result",
      },
    ]);
    setSelectedCode(initialLinks[0].code);
    setCacheHits(0);
  }

  return (
    <main className="app-shell">
      <section className="command-band">
        <div className="brand-stack">
          <span className="eyebrow">Agentic URL Shortener</span>
          <h1>MCP link control room</h1>
          <p>
            A natural-language URL manager modeled on the shared assignment:
            ReAct planning, MCP tools, analytics, and semantic cache behavior.
          </p>
        </div>

        <form className="command-panel" onSubmit={handleSubmit}>
          <label htmlFor="agent-command">Agent command</label>
          <div className="command-row">
            <input
              id="agent-command"
              value={prompt}
              onChange={(event) => setPrompt(event.target.value)}
              placeholder="Shorten https://example.com as demo-link"
            />
            <button type="submit">Run</button>
          </div>
          <div className="prompt-chips" aria-label="Example prompts">
            {examplePrompts.map((example) => (
              <button key={example} type="button" onClick={() => setPrompt(example)}>
                {example}
              </button>
            ))}
          </div>
        </form>
      </section>

      <section className="metrics-grid" aria-label="Workspace metrics">
        <Metric label="Active links" value={activeLinks.length.toString()} detail="SQLite-style records" />
        <Metric label="Tracked clicks" value={totalClicks.toString()} detail="Redirect events" />
        <Metric label="Cache hits" value={cacheHits.toString()} detail="Semantic reuse" />
        <Metric label="Top code" value={topLink?.code ?? "none"} detail={`${topLink?.clicks ?? 0} clicks`} />
      </section>

      <section className="workspace-grid">
        <div className="console-card">
          <div className="section-heading">
            <div>
              <span className="eyebrow">Conversation</span>
              <h2>Agent transcript</h2>
            </div>
            <button type="button" className="quiet-button" onClick={resetWorkspace}>
              Reset
            </button>
          </div>
          <div className="transcript" aria-live="polite">
            {messages.slice(-8).map((message) => (
              <article key={message.id} className={`message ${message.role}`}>
                <span>{message.role === "agent" ? "Agent" : "User"}</span>
                <p>{message.text}</p>
                {message.meta ? <small>{message.meta}</small> : null}
              </article>
            ))}
          </div>
        </div>

        <div className="trace-card">
          <div className="section-heading">
            <div>
              <span className="eyebrow">ReAct Loop</span>
              <h2>Reason, act, observe</h2>
            </div>
          </div>
          <div className="trace-list">
            {trace.map((item) => (
              <article key={item.id} className={`trace-step ${item.tone}`}>
                <span>{item.stage}</span>
                <h3>{item.label}</h3>
                <p>{item.detail}</p>
              </article>
            ))}
          </div>
        </div>
      </section>

      <section className="links-section">
        <div className="section-heading">
          <div>
            <span className="eyebrow">URL Store</span>
            <h2>Short links and analytics</h2>
          </div>
        </div>
        <div className="link-grid">
          <div className="link-list">
            {activeLinks.map((link) => (
              <button
                key={link.id}
                type="button"
                className={`link-row ${selectedLink?.id === link.id ? "selected" : ""}`}
                onClick={() => setSelectedCode(link.code)}
              >
                <span>
                  <strong>{link.code}</strong>
                  <small>{link.title}</small>
                </span>
                <span>{link.clicks}</span>
              </button>
            ))}
          </div>

          <div className="detail-panel">
            {selectedLink ? (
              <>
                <div className="selected-header">
                  <div>
                    <span className="eyebrow">Selected route</span>
                    <h3>{selectedLink.code}</h3>
                  </div>
                  <div className="route-actions">
                    <button type="button" onClick={() => copyShortUrl(selectedLink.code)}>
                      Copy
                    </button>
                    <button type="button" onClick={() => openDestination(selectedLink)}>
                      Open
                    </button>
                  </div>
                </div>
                <p className="destination">{selectedLink.longUrl}</p>
                <div className="visual-row">
                  <div className="qr-tile" aria-label={`Code pattern for ${selectedLink.code}`}>
                    {qrCells(selectedLink.code).map((filled, index) => (
                      <span key={`${selectedLink.code}-${index}`} className={filled ? "filled" : ""} />
                    ))}
                  </div>
                  <div className="device-bars">
                    {deviceBreakdown(selectedLink).map((item) => (
                      <div key={item.device} className="bar-row">
                        <span>{item.device}</span>
                        <div>
                          <i style={{ width: item.width }} />
                        </div>
                        <strong>{item.count}</strong>
                      </div>
                    ))}
                  </div>
                </div>
                <div className="recent-visits">
                  {selectedLink.visits.slice(0, 4).map((visit) => (
                    <span key={visit.id}>
                      {visit.city} / {visit.device} / {visit.referrer}
                    </span>
                  ))}
                </div>
              </>
            ) : (
              <p>No active links yet.</p>
            )}
          </div>
        </div>
      </section>

      <section className="ops-grid">
        <div className="tool-card">
          <div className="section-heading">
            <div>
              <span className="eyebrow">MCP Server</span>
              <h2>Tool registry</h2>
            </div>
          </div>
          <div className="tool-list">
            {tools.map((tool) => (
              <article key={tool.name}>
                <div>
                  <h3>{tool.name}</h3>
                  <p>{tool.description}</p>
                </div>
                <span>{tool.transport}</span>
                <strong>{tool.calls}</strong>
                <small>{tool.lastRun}</small>
              </article>
            ))}
          </div>
        </div>

        <div className="cache-card">
          <div className="section-heading">
            <div>
              <span className="eyebrow">Semantic Cache</span>
              <h2>Prompt memory</h2>
            </div>
          </div>
          <div className="cache-list">
            {cache.length ? (
              cache.slice(0, 5).map((entry) => (
                <article key={entry.id}>
                  <span>{entry.hits} hits</span>
                  <p>{entry.fingerprint || "cached command"}</p>
                </article>
              ))
            ) : (
              <p className="empty-state">Run a command to seed the cache.</p>
            )}
          </div>
          <div className="trend-card">
            <span className="eyebrow">Click trend</span>
            <div className="mini-chart" aria-label="Click trend chart">
              {trend.map(([label, value]) => (
                <div key={label}>
                  <i style={{ height: `${Math.max(14, value * 11)}px` }} />
                  <span>{label}</span>
                </div>
              ))}
            </div>
          </div>
        </div>
      </section>

      <section className="architecture-strip" aria-label="Agent architecture">
        {["Prompt", "Semantic Cache", "Planner", "MCP Tools", "URL Store", "Analytics"].map((item, index) => (
          <div key={item} className={index === 1 && cacheHits > 0 ? "active" : ""}>
            <span>{String(index + 1).padStart(2, "0")}</span>
            <strong>{item}</strong>
          </div>
        ))}
      </section>
    </main>
  );
}

function Metric({ label, value, detail }: { label: string; value: string; detail: string }) {
  return (
    <article className="metric-card">
      <span>{label}</span>
      <strong>{value}</strong>
      <small>{detail}</small>
    </article>
  );
}
