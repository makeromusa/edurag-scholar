"use client";

import React, { useState, useRef, useEffect } from "react";
import {
  Send,
  Globe,
  Sparkles,
  BookOpen,
  User,
  Bot,
  Paperclip,
  FileText,
  X,
  GraduationCap,
  Lock,
  LogIn,
  AlertCircle,
} from "lucide-react";
import { AcademicMarkdown } from "./AcademicMarkdown";
import { ActiveCitation } from "./DocumentViewer";
import { useAuth } from "@/lib/AuthContext";
import { API_BASE_URL } from "@/config/api";
import { supabase } from "@/lib/supabase";

interface AttachedFileMeta {
  name: string;
  type: "image" | "document";
  previewUrl?: string;
  size?: string;
}

interface Message {
  id: string;
  sender: "user" | "assistant";
  content: string;
  citations?: ActiveCitation[];
  external_sources?: { type: string; title: string; url: string }[];
  web_search_used?: boolean;
  attachedFile?: AttachedFileMeta;
}

interface ExternalSource {
  type: string;
  title: string;
  url: string;
}

interface PendingAttachment {
  file: File;
  name: string;
  type: "image" | "document";
  base64: string;
  previewUrl?: string;
  sizeFormatted: string;
}

interface StoredConversation {
  sessionId: string;
  messages: unknown[];
  draft?: unknown;
}

function isActiveCitation(value: unknown): value is ActiveCitation {
  if (!value || typeof value !== "object") return false;
  const citation = value as Record<string, unknown>;
  return citation.type === "local_slide" || citation.type === "web";
}

function isExternalSource(value: unknown): value is ExternalSource {
  if (!value || typeof value !== "object") return false;
  const source = value as Record<string, unknown>;
  if (
    typeof source.type === "string" &&
    typeof source.title === "string" &&
    typeof source.url === "string"
  ) {
    try {
      const url = new URL(source.url);
      return url.protocol === "https:" || url.protocol === "http:";
    } catch {
      return false;
    }
  }
  return false;
}

class ChatApiError extends Error {
  constructor(
    message: string,
    readonly needsSignIn = false,
  ) {
    super(message);
    this.name = "ChatApiError";
  }
}

const MAX_STORED_MESSAGES = 80;
const MAX_ATTACHMENT_BYTES = 20 * 1024 * 1024;

function createConversationId() {
  if (typeof crypto !== "undefined" && "randomUUID" in crypto) {
    return crypto.randomUUID();
  }
  return `chat-${Date.now()}-${Math.random().toString(36).slice(2)}`;
}

function parseStoredMessage(value: unknown): Message | null {
  if (!value || typeof value !== "object") return null;
  const record = value as Record<string, unknown>;
  if (
    typeof record.id !== "string" ||
    (record.sender !== "user" && record.sender !== "assistant") ||
    typeof record.content !== "string"
  ) {
    return null;
  }

  const citations = Array.isArray(record.citations)
    ? record.citations.filter(isActiveCitation)
    : undefined;
  const sources = Array.isArray(record.external_sources)
    ? record.external_sources.filter(isExternalSource)
    : undefined;

  let attachedFile: AttachedFileMeta | undefined;
  if (record.attachedFile && typeof record.attachedFile === "object") {
    const file = record.attachedFile as Record<string, unknown>;
    if (
      typeof file.name === "string" &&
      (file.type === "image" || file.type === "document")
    ) {
      attachedFile = {
        name: file.name,
        type: file.type,
        size: typeof file.size === "string" ? file.size : undefined,
      };
    }
  }

  return {
    id: record.id,
    sender: record.sender,
    content: record.content,
    citations,
    external_sources: sources,
    web_search_used: typeof record.web_search_used === "boolean" ? record.web_search_used : undefined,
    attachedFile,
  };
}

interface ChatViewProps {
  unitCode: string;
  unitName: string;
  onSelectCitation: (citation: ActiveCitation) => void;
  onOpenProfessorMode?: (topic?: string) => void;
}

export const ChatView: React.FC<ChatViewProps> = ({
  unitCode,
  unitName,
  onSelectCitation,
  onOpenProfessorMode,
}) => {
  const { session, user, profile, openAuthModal } = useAuth();
  const studentName =
    profile?.full_name ||
    user?.user_metadata?.full_name ||
    user?.email?.split("@")[0] ||
    "Scholar";
  const conversationKey = user?.id
    ? `edurag:chat:v1:${user.id}:${unitCode.toUpperCase()}`
    : null;
  const [messages, setMessages] = useState<Message[]>([]);
  const [inputQuery, setInputQuery] = useState("");
  const [deepSearch, setDeepSearch] = useState(false);
  const [isLoading, setIsLoading] = useState(false);
  const [pendingAttachment, setPendingAttachment] = useState<PendingAttachment | null>(null);
  const [requestError, setRequestError] = useState<{ message: string; needsSignIn?: boolean } | null>(null);
  const [localHistoryError, setLocalHistoryError] = useState<string | null>(null);
  const [serverHistoryWarning, setServerHistoryWarning] = useState<string | null>(null);
  const [attachmentError, setAttachmentError] = useState<string | null>(null);
  const [apiStatus, setApiStatus] = useState<"checking" | "reachable" | "unreachable">("checking");
  const [loadedConversationKey, setLoadedConversationKey] = useState<string | null>(null);

  const messagesEndRef = useRef<HTMLDivElement>(null);
  const fileInputRef = useRef<HTMLInputElement>(null);
  const sessionIdRef = useRef<string | null>(null);
  const requestControllerRef = useRef<AbortController | null>(null);
  const activeRequestIdRef = useRef<string | null>(null);
  const conversationKeyRef = useRef(conversationKey);
  conversationKeyRef.current = conversationKey;

  useEffect(() => {
    const welcomeMessage: Message = {
      id: "welcome",
      sender: "assistant",
      content: `Hello ${studentName}. I’m ready to help with **${unitCode}: ${unitName}**. Ask a question, attach a past paper, or share a diagram for a step-by-step explanation.`,
    };

    setRequestError(null);
    setLocalHistoryError(null);
    setServerHistoryWarning(null);
    setAttachmentError(null);
    setPendingAttachment(null);

    if (!conversationKey) {
      sessionIdRef.current = null;
      setMessages([welcomeMessage]);
      setInputQuery("");
      setLoadedConversationKey(null);
      return;
    }

    let restoredMessages: Message[] = [];
    let sessionId = createConversationId();
    setInputQuery("");
    try {
      const saved = localStorage.getItem(conversationKey);
      if (saved) {
        const parsed: unknown = JSON.parse(saved);
        if (parsed && typeof parsed === "object") {
          const conversation = parsed as Partial<StoredConversation>;
          if (typeof conversation.sessionId === "string") {
            sessionId = conversation.sessionId;
          }
          if (Array.isArray(conversation.messages)) {
            restoredMessages = conversation.messages
              .map(parseStoredMessage)
              .filter((message): message is Message => message !== null)
              .slice(-MAX_STORED_MESSAGES);
          }
          setInputQuery(typeof conversation.draft === "string" ? conversation.draft : "");
        }
      }
    } catch (error) {
      console.warn("Could not restore this browser's saved chat history:", error);
      setLocalHistoryError("Saved chat history could not be read from this browser.");
    }

    sessionIdRef.current = sessionId;
    setMessages(
      restoredMessages.length > 0
        ? restoredMessages
        : [
            {
              ...welcomeMessage,
              id: `welcome-${sessionId}`,
            },
          ],
    );
    setLoadedConversationKey(conversationKey);
  }, [conversationKey, studentName, unitCode, unitName]);

  useEffect(() => {
    if (!conversationKey || loadedConversationKey !== conversationKey || !sessionIdRef.current) {
      return;
    }

    const serializableMessages = messages.slice(-MAX_STORED_MESSAGES).map((message) => ({
      ...message,
      attachedFile: message.attachedFile
        ? {
            name: message.attachedFile.name,
            type: message.attachedFile.type,
            size: message.attachedFile.size,
          }
        : undefined,
    }));

    try {
      let messagesToStore = serializableMessages;
      let serializedConversation = JSON.stringify({
        sessionId: sessionIdRef.current,
        messages: messagesToStore,
        draft: inputQuery,
      });
      while (serializedConversation.length > 500_000 && messagesToStore.length > 1) {
        messagesToStore = messagesToStore.slice(1);
        serializedConversation = JSON.stringify({
          sessionId: sessionIdRef.current,
          messages: messagesToStore,
          draft: inputQuery,
        });
      }
      if (serializedConversation.length > 500_000) {
        throw new Error("Chat history exceeds the local storage limit.");
      }
      localStorage.setItem(
        conversationKey,
        serializedConversation,
      );
      setLocalHistoryError(null);
    } catch (error) {
      console.warn("Could not save this browser's chat history:", error);
      setLocalHistoryError("This browser could not save the latest chat history.");
    }
  }, [conversationKey, loadedConversationKey, messages, inputQuery]);

  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: "smooth", block: "end" });
  }, [messages, isLoading]);

  useEffect(() => {
    const controller = new AbortController();
    let active = true;
    const timeoutId = window.setTimeout(() => controller.abort(), 8_000);

    fetch(`${API_BASE_URL}/api/health`, { signal: controller.signal, cache: "no-store" })
      .then(async (response) => {
        if (!response.ok) throw new Error(`Health check returned HTTP ${response.status}`);
        const health: unknown = await response.json();
        if (
          !health ||
          typeof health !== "object" ||
          (health as Record<string, unknown>).status !== "healthy"
        ) {
          throw new Error("Health check returned an unexpected response");
        }
        if (active) setApiStatus("reachable");
      })
      .catch(() => {
        if (active) setApiStatus("unreachable");
      })
      .finally(() => window.clearTimeout(timeoutId));

    return () => {
      active = false;
      controller.abort();
      window.clearTimeout(timeoutId);
    };
  }, []);

  useEffect(() => {
    activeRequestIdRef.current = null;
    requestControllerRef.current?.abort();
    requestControllerRef.current = null;
    setIsLoading(false);
  }, [conversationKey]);

  const formatFileSize = (bytes: number) => {
    if (bytes < 1024) return bytes + " B";
    if (bytes < 1024 * 1024) return (bytes / 1024).toFixed(1) + " KB";
    return (bytes / (1024 * 1024)).toFixed(1) + " MB";
  };

  const processFile = (file: File) => {
    setAttachmentError(null);
    setPendingAttachment(null);
    if (file.size > MAX_ATTACHMENT_BYTES) {
      setAttachmentError("Files must be 20 MB or smaller.");
      return;
    }
    const isImage =
      file.type.startsWith("image/") ||
      /\.(png|jpe?g|webp|gif|bmp)$/i.test(file.name);

    const reader = new FileReader();
    reader.onload = () => {
      if (typeof reader.result !== "string") {
        setAttachmentError("This file could not be read. Try another file.");
        return;
      }
      const base64Str = reader.result;
      setPendingAttachment({
        file,
        name: file.name,
        type: isImage ? "image" : "document",
        base64: base64Str,
        previewUrl: isImage ? base64Str : undefined,
        sizeFormatted: formatFileSize(file.size),
      });
    };
    reader.onerror = () => setAttachmentError("This file could not be read. Try another file.");
    try {
      reader.readAsDataURL(file);
    } catch {
      setAttachmentError("This file could not be read. Try another file.");
    }
  };

  const handleFileSelect = (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    processFile(file);
    e.target.value = "";
  };

  const handlePaste = (e: React.ClipboardEvent) => {
    const items = e.clipboardData?.items;
    if (!items) return;
    for (let i = 0; i < items.length; i++) {
      if (items[i].type.indexOf("image") !== -1) {
        const file = items[i].getAsFile();
        if (file) {
          processFile(file);
          break;
        }
      }
    }
  };

  const handleSendMessage = async (e?: React.FormEvent, customQuery?: string) => {
    if (e) e.preventDefault();
    if (!user) {
      openAuthModal();
      return;
    }
    if (!session?.access_token) {
      setRequestError({
        message: "Your sign-in session is unavailable. Sign in again before sending this message.",
        needsSignIn: true,
      });
      return;
    }
    const query = (customQuery || inputQuery).trim();
    if ((!query && !pendingAttachment) || isLoading) return;

    const effectiveQuery =
      query ||
      (pendingAttachment?.type === "image"
        ? `Please carefully analyze this attached image/diagram and solve or explain it step-by-step for ${unitCode}.`
        : `Please examine this attached document for ${unitCode} and provide a comprehensive academic analysis.`);

    const attached = pendingAttachment ? { ...pendingAttachment } : null;

    const userMsg: Message = {
      id: Date.now().toString(),
      sender: "user",
      content: effectiveQuery,
      attachedFile: attached
        ? {
            name: attached.name,
            type: attached.type,
            previewUrl: attached.previewUrl,
            size: attached.sizeFormatted,
          }
        : undefined,
    };

    setMessages((prev) => [...prev, userMsg]);
    setInputQuery("");
    setPendingAttachment(null);
    setRequestError(null);
    setAttachmentError(null);
    setIsLoading(true);

    const requestSessionId = sessionIdRef.current || createConversationId();
    const requestId = createConversationId();
    const requestConversationKey = conversationKey;
    sessionIdRef.current = requestSessionId;
    const controller = new AbortController();
    requestControllerRef.current = controller;
    activeRequestIdRef.current = requestId;
    const timeoutId = window.setTimeout(() => controller.abort(), 210_000);

    try {
      const requestBody = JSON.stringify({
        unit_code: unitCode,
        query: effectiveQuery,
        session_id: requestSessionId,
        deep_search: deepSearch,
        image_base64: attached?.type === "image" ? attached.base64 : undefined,
        attached_file_base64: attached?.base64,
        attached_file_name: attached?.name,
      });
      const sendRequest = (accessToken: string) =>
        fetch(`${API_BASE_URL}/api/chat`, {
          method: "POST",
          headers: {
            "Content-Type": "application/json",
            Authorization: `Bearer ${accessToken}`,
          },
          signal: controller.signal,
          body: requestBody,
        });

      let res = await sendRequest(session.access_token);
      if (res.status === 401) {
        const { data: refreshed, error } = await supabase.auth.refreshSession();
        if (error || !refreshed.session?.access_token) {
          throw new ChatApiError(
            "Your sign-in has expired. Sign in again; your draft will stay here.",
            true,
          );
        }
        res = await sendRequest(refreshed.session.access_token);
      }
      setApiStatus("reachable");
      if (requestConversationKey !== conversationKeyRef.current) return;

      const responseText = await res.text();
      let data: Record<string, unknown> = {};
      if (responseText) {
        try {
          const parsed: unknown = JSON.parse(responseText);
          if (parsed && typeof parsed === "object") {
            data = parsed as Record<string, unknown>;
          }
        } catch {
          if (res.ok) {
            throw new ChatApiError("The server returned an unreadable response. Please retry.");
          }
          data.detail = responseText.slice(0, 300);
        }
      }

      if (!res.ok) {
        const detail =
          typeof data.detail === "string"
            ? data.detail
            : Array.isArray(data.detail)
              ? data.detail
                  .map((item) =>
                    item && typeof item === "object" && "msg" in item
                      ? String(item.msg)
                      : "",
                  )
                  .filter(Boolean)
                  .join("; ")
              : "";
        const message =
          res.status === 401
            ? "Your sign-in has expired. Sign in again; your draft will stay here."
            : res.status === 413
              ? "This attachment is too large for the server. Choose a smaller file."
              : res.status === 422
                ? `The request was not accepted${detail ? `: ${detail}` : "."}`
                : res.status === 429
                  ? "You’ve reached the short-term chat limit. Wait a minute, then retry."
                  : res.status >= 500
                    ? `The academic service encountered an error (HTTP ${res.status}). Your draft is preserved; please retry shortly.`
                    : detail || `The request failed (HTTP ${res.status}). Your draft is preserved.`;
        throw new ChatApiError(message, res.status === 401);
      }

      if (typeof data.answer !== "string" || !data.answer.trim()) {
        throw new ChatApiError("The academic service returned an empty answer. Please retry.");
      }

      const assistantMsg: Message = {
        id: (Date.now() + 1).toString(),
        sender: "assistant",
        content: data.answer,
        citations: Array.isArray(data.citations) ? data.citations.filter(isActiveCitation) : [],
        external_sources: Array.isArray(data.external_sources)
          ? data.external_sources.filter(isExternalSource)
          : [],
        web_search_used: typeof data.web_search_used === "boolean" ? data.web_search_used : undefined,
      };

      setMessages((prev) => [...prev, assistantMsg]);
      if (data.transcript_persisted === false) {
        setServerHistoryWarning(
          "Answer received, but server history could not be saved. This browser keeps a local copy.",
        );
      } else {
        setServerHistoryWarning(null);
      }
    } catch (error: unknown) {
      if (requestConversationKey !== conversationKeyRef.current) return;
      const message =
        error instanceof ChatApiError
          ? error.message
          : error instanceof DOMException && error.name === "AbortError"
          ? "The request timed out after 3.5 minutes. Your draft is restored; retry when ready."
            : error instanceof TypeError
              ? typeof navigator !== "undefined" && !navigator.onLine
                ? "You appear to be offline. Reconnect and retry; your draft is preserved."
                : "Could not reach the chat service. Check your connection and retry; your draft is preserved."
              : "The request failed unexpectedly. Your draft is restored; please retry.";

      setMessages((prev) => prev.filter((message) => message.id !== userMsg.id));
      setInputQuery(query);
      setPendingAttachment(attached);
      if (error instanceof TypeError) setApiStatus("unreachable");
      setRequestError({
        message,
        needsSignIn: error instanceof ChatApiError && error.needsSignIn,
      });
    } finally {
      window.clearTimeout(timeoutId);
      if (activeRequestIdRef.current === requestId) {
        requestControllerRef.current = null;
        activeRequestIdRef.current = null;
        setIsLoading(false);
      }
    }
  };

  return (
    <div className="flex h-full min-h-[28rem] min-w-0 flex-col bg-stone-50 text-slate-800">
      {/* Unit Header */}
      <div className="flex shrink-0 flex-wrap items-center justify-between gap-3 border-b border-stone-200 bg-white px-3 py-3 shadow-sm sm:px-5">
        <div className="min-w-0">
          <div className="flex flex-wrap items-center gap-2">
            <h2 className="text-sm font-bold text-slate-800 sm:text-base">{unitCode}</h2>
            <span className="rounded-md border border-emerald-200 bg-emerald-50 px-2 py-0.5 text-[11px] font-semibold text-emerald-800">
              Unit Isolated
            </span>
          </div>
          <p className="max-w-[min(60vw,36rem)] truncate text-xs font-medium text-slate-500">{unitName}</p>
        </div>

        <div className="flex shrink-0 items-center gap-2">
          <span
            className="inline-flex h-9 items-center gap-2 rounded-lg border border-stone-200 px-2.5 text-xs text-slate-600"
            role="status"
            aria-label={`Chat API ${apiStatus}`}
            title={`Chat API ${apiStatus}`}
          >
            <span
              className={`h-2 w-2 rounded-full ${
                apiStatus === "reachable"
                  ? "bg-emerald-500"
                  : apiStatus === "unreachable"
                    ? "bg-rose-500"
                    : "animate-pulse bg-amber-400"
              }`}
              aria-hidden="true"
            />
            <span className="text-[10px] sm:text-xs">
              {apiStatus === "reachable"
                ? "Online"
                : apiStatus === "unreachable"
                  ? "Offline"
                  : "Checking"}
            </span>
          </span>
          <button
            type="button"
            onClick={() => setDeepSearch((enabled) => !enabled)}
            aria-pressed={deepSearch}
            className={`inline-flex h-9 items-center gap-1.5 rounded-lg border px-2.5 text-xs font-medium transition sm:px-3 ${
              deepSearch
                ? "border-emerald-300 bg-emerald-50 text-emerald-800"
                : "border-stone-200 bg-white text-slate-600 hover:border-stone-300 hover:text-slate-900"
            }`}
            title="Use academic web search in addition to course materials"
          >
            <Globe className="h-3.5 w-3.5" aria-hidden="true" />
            <span className="hidden sm:inline">{deepSearch ? "Web search on" : "Web search auto"}</span>
            <span className="sm:hidden">Web {deepSearch ? "on" : "auto"}</span>
          </button>
        </div>
      </div>

      {/* Messages Stream */}
      {(localHistoryError || serverHistoryWarning) && (
        <div className="shrink-0 space-y-2 px-3 pt-3 sm:px-5">
          {localHistoryError && (
            <p className="rounded-lg border border-amber-200 bg-amber-50 px-3 py-2 text-xs text-amber-900" role="status">
              {localHistoryError}
            </p>
          )}
          {serverHistoryWarning && (
            <p className="rounded-lg border border-amber-200 bg-amber-50 px-3 py-2 text-xs text-amber-900" role="status">
              {serverHistoryWarning}
            </p>
          )}
        </div>
      )}

      <div
        className="min-h-0 flex-1 space-y-4 overflow-y-auto overscroll-contain px-3 py-4 sm:px-5"
        role="log"
        aria-live="polite"
        aria-label="Conversation"
      >
        {messages.map((msg) => (
          <div
            key={msg.id}
            className={`flex gap-2.5 text-sm leading-relaxed sm:gap-3 ${
              msg.sender === "user" ? "justify-end" : "justify-start"
            }`}
          >
            {msg.sender === "assistant" && (
              <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-xl bg-emerald-700 text-white shadow-sm">
                <Bot className="h-4 w-4" aria-hidden="true" />
              </div>
            )}

            <div
              className={`max-w-[88%] break-words rounded-2xl px-3.5 py-3 shadow-sm [overflow-wrap:anywhere] sm:max-w-2xl sm:px-4 sm:py-3.5 ${
                msg.sender === "user"
                  ? "rounded-br-md bg-emerald-800 text-white"
                  : "rounded-bl-md border border-stone-200 bg-white text-slate-800"
              }`}
            >
              {/* Attached File/Image in message */}
              {msg.attachedFile && (
                <div className="mb-2.5">
                  {msg.attachedFile.type === "image" && msg.attachedFile.previewUrl ? (
                    <div className="max-w-sm overflow-hidden rounded-lg border border-stone-200">
                      <img
                        src={msg.attachedFile.previewUrl}
                        alt={msg.attachedFile.name}
                        className="max-h-56 w-auto rounded-lg bg-stone-100 object-contain"
                      />
                      <div className="truncate bg-slate-900/80 px-2.5 py-1 text-[11px] text-slate-200">
                        📷 {msg.attachedFile.name} ({msg.attachedFile.size})
                      </div>
                    </div>
                  ) : (
                    <div className="flex max-w-xs items-center gap-2 rounded-lg border border-emerald-200 bg-emerald-50 px-3 py-1.5 text-xs text-emerald-950">
                      <FileText className="h-4 w-4 shrink-0 text-emerald-700" />
                      <div className="truncate">
                        <p className="font-semibold truncate">{msg.attachedFile.name}</p>
                        <span className="text-[10px] text-emerald-700">{msg.attachedFile.size}</span>
                      </div>
                    </div>
                  )}
                </div>
              )}

              <div className="w-full">
                <AcademicMarkdown content={msg.content} />
              </div>

              {/* Citations Badges */}
              {msg.citations && msg.citations.length > 0 && (
                <div className="mt-3 border-t border-stone-200 pt-2.5">
                  <span className="text-[10px] font-bold text-slate-500 uppercase tracking-wider block mb-1">
                    Lecturer Slide Citations:
                  </span>
                  <div className="flex flex-wrap gap-1.5">
                    {msg.citations.map((c, i) => (
                      <button
                        key={i}
                        onClick={() => onSelectCitation(c)}
                        className="flex items-center gap-1.5 rounded-lg border border-emerald-200 bg-emerald-50 px-2.5 py-1 text-xs font-semibold text-emerald-800 transition hover:bg-emerald-100"
                      >
                        <BookOpen className="h-3 w-3 text-emerald-700" aria-hidden="true" />
                        <span>Slide {c.page_number}</span>
                      </button>
                    ))}
                  </div>
                </div>
              )}

              {/* Web Sources Badges */}
              {msg.external_sources && msg.external_sources.length > 0 && (
                <div className="mt-2.5 border-t border-stone-200 pt-2">
                  <span className="text-[10px] font-bold text-emerald-600 uppercase tracking-wider block mb-1">
                    External Academic Sources:
                  </span>
                  <div className="flex flex-wrap gap-1.5">
                    {msg.external_sources.map((ext, i) => (
                      <a
                        key={i}
                        href={ext.url}
                        target="_blank"
                        rel="noopener noreferrer"
                        className="flex items-center gap-1 rounded-lg border border-emerald-200 bg-emerald-50 px-2.5 py-1 text-xs font-semibold text-emerald-800 transition hover:bg-emerald-100"
                      >
                        <Globe className="h-3 w-3 text-emerald-700" aria-hidden="true" />
                        <span className="truncate max-w-[160px]">{ext.title || ext.url}</span>
                      </a>
                    ))}
                  </div>
                </div>
              )}
            </div>

            {msg.sender === "user" && (
              <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-xl bg-stone-200 font-bold text-slate-700">
                <User className="h-4 w-4" aria-hidden="true" />
              </div>
            )}
          </div>
        ))}

        {isLoading && (
          <div className="flex items-center justify-start gap-3 text-sm text-slate-500" role="status">
            <div className="flex h-8 w-8 shrink-0 animate-pulse items-center justify-center rounded-xl bg-emerald-700 text-white">
              <Sparkles className="h-4 w-4" />
            </div>
            <span className="animate-pulse">
              Synthesizing response from {unitCode} lecture notes & verified materials...
            </span>
          </div>
        )}

        <div ref={messagesEndRef} />
      </div>

      {/* Suggested Fast Prompts */}
      <div className="flex shrink-0 gap-2 overflow-x-auto border-t border-stone-200 bg-white px-3 py-2.5 sm:px-5">
        {onOpenProfessorMode && (
          <button
            type="button"
            onClick={() => onOpenProfessorMode(inputQuery.trim() || undefined)}
            className="flex shrink-0 items-center gap-1.5 rounded-full border border-emerald-200 bg-emerald-50 px-3.5 py-1.5 text-xs font-semibold text-emerald-800 shadow-sm transition hover:bg-emerald-100"
            title="Open professor teaching mode"
          >
            <GraduationCap className="h-3.5 w-3.5 text-emerald-700" aria-hidden="true" />
            <span>Professor mode</span>
          </button>
        )}
        {[
          "Solve this past paper question step-by-step",
          "Explain the formula or diagram in detail",
          "What are the common exam pitfalls for this topic?",
        ].map((prompt, idx) => (
          <button
            key={idx}
            onClick={() => {
              if (!user) {
                openAuthModal();
                return;
              }
              handleSendMessage(undefined, prompt);
            }}
            disabled={isLoading}
            className="shrink-0 rounded-full border border-stone-200 bg-stone-50 px-3.5 py-1.5 text-xs font-medium text-slate-600 transition hover:border-stone-300 hover:bg-stone-100 hover:text-emerald-800 disabled:opacity-50"
          >
            {prompt}
          </button>
        ))}
      </div>

      {/* Attachment Preview Banner */}
      {pendingAttachment && (
        <div className="flex shrink-0 items-center justify-between border-t border-stone-200 bg-stone-100 px-3 py-2.5 sm:px-5">
          <div className="flex items-center gap-3 min-w-0">
            {pendingAttachment.type === "image" && pendingAttachment.previewUrl ? (
              <img
                src={pendingAttachment.previewUrl}
                alt="Attachment Preview"
                className="h-10 w-10 rounded-lg object-cover border border-slate-300 shrink-0"
              />
            ) : (
              <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-lg border border-emerald-200 bg-emerald-100 text-emerald-700">
                <FileText className="h-5 w-5" />
              </div>
            )}
            <div className="min-w-0">
              <div className="flex items-center gap-2">
                <span className="max-w-[220px] truncate text-xs font-semibold text-slate-800 sm:max-w-md">
                  {pendingAttachment.name}
                </span>
                <span className="rounded bg-slate-200 px-1.5 py-0.5 text-[10px] text-slate-600">
                  {pendingAttachment.sizeFormatted}
                </span>
              </div>
              <p className="text-[11px] font-medium text-emerald-800">
                {pendingAttachment.type === "image"
                  ? "Vision-ready: Visual formula, graph & diagram inspection enabled"
                  : "Document context: Will be extracted and analyzed with lecture notes"}
              </p>
            </div>
          </div>
          <button
            type="button"
            onClick={() => setPendingAttachment(null)}
            aria-label="Remove attachment"
            className="rounded-lg p-1.5 text-slate-500 transition hover:bg-stone-200 hover:text-slate-900"
            title="Remove attachment"
          >
            <X className="h-4 w-4" />
          </button>
        </div>
      )}

      {/* Input Box */}
      <div className="shrink-0 border-t border-stone-200 bg-white p-3 pb-[max(0.75rem,env(safe-area-inset-bottom))] sm:p-4">
        {requestError && (
          <div
            className="mb-3 flex items-start gap-2 rounded-xl border border-rose-200 bg-rose-50 px-3 py-2.5 text-sm text-rose-900"
            role="alert"
          >
            <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
            <div className="flex min-w-0 flex-1 flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
              <p>{requestError.message}</p>
              {requestError.needsSignIn && (
                <button
                  type="button"
                  onClick={openAuthModal}
                  className="inline-flex shrink-0 items-center justify-center gap-1.5 self-start rounded-lg bg-rose-800 px-3 py-1.5 text-xs font-semibold text-white transition hover:bg-rose-700 sm:self-auto"
                >
                  <LogIn className="h-3.5 w-3.5" aria-hidden="true" />
                  Sign in again
                </button>
              )}
            </div>
            <button
              type="button"
              onClick={() => setRequestError(null)}
              className="rounded p-1 text-rose-700 transition hover:bg-rose-100"
              aria-label="Dismiss error"
            >
              <X className="h-4 w-4" aria-hidden="true" />
            </button>
          </div>
        )}
        {attachmentError && (
          <p className="mb-3 rounded-lg border border-amber-200 bg-amber-50 px-3 py-2 text-xs text-amber-900" role="alert">
            {attachmentError}
          </p>
        )}
        {!user ? (
          <div className="flex flex-col justify-between gap-3 rounded-xl border border-emerald-200 bg-emerald-50/80 p-3 sm:flex-row sm:items-center sm:px-4">
            <div className="flex items-center gap-2 text-xs font-medium text-emerald-950">
              <Lock className="h-4 w-4 shrink-0 text-emerald-700" aria-hidden="true" />
              <span>
                <strong>Sign in to chat.</strong> Your questions and course materials stay tied to your account.
              </span>
            </div>
            <button
              type="button"
              onClick={openAuthModal}
              className="inline-flex shrink-0 cursor-pointer items-center justify-center gap-1.5 rounded-lg bg-emerald-800 px-4 py-2 text-xs font-bold text-white shadow-sm transition hover:bg-emerald-700"
            >
              <LogIn className="h-3.5 w-3.5" aria-hidden="true" />
              <span>Sign In to Chat</span>
            </button>
          </div>
        ) : (
          <form onSubmit={(e) => handleSendMessage(e)} onPaste={handlePaste} aria-label="Send a message">
            {/* Hidden File Input */}
            <input
              ref={fileInputRef}
              type="file"
              accept="image/*,.pdf,.txt,.docx,.md,.py,.c,.cpp,.java,.sql"
              className="hidden"
              aria-label="Attach a file"
              onChange={handleFileSelect}
            />

            <div className="flex items-end gap-2 rounded-2xl border border-stone-300 bg-stone-50 px-2.5 py-2 shadow-sm transition focus-within:border-emerald-600 focus-within:bg-white focus-within:ring-2 focus-within:ring-emerald-100 sm:px-3">
              {/* Attach Button */}
              <button
                type="button"
                onClick={() => fileInputRef.current?.click()}
                className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl text-slate-500 transition hover:bg-stone-200 hover:text-emerald-800 focus-visible:outline focus-visible:outline-2 focus-visible:outline-emerald-600"
                title="Attach past paper PDF, question screenshot, or diagram (or Ctrl+V to paste)"
                aria-label="Attach a file"
                disabled={isLoading}
              >
                <Paperclip className="h-4 w-4" aria-hidden="true" />
              </button>

              <textarea
                rows={1}
                value={inputQuery}
                onChange={(e) => {
                  setInputQuery(e.target.value);
                  if (requestError) setRequestError(null);
                }}
                onKeyDown={(e) => {
                  if (e.key === "Enter" && !e.shiftKey) {
                    e.preventDefault();
                    e.currentTarget.form?.requestSubmit();
                  }
                }}
                placeholder={
                  pendingAttachment
                    ? `Ask about ${pendingAttachment.name}…`
                    : `Ask a question about ${unitCode}…`
                }
                aria-label="Your message"
                className="max-h-32 min-h-10 min-w-0 flex-1 resize-none overflow-y-auto bg-transparent py-2 text-sm leading-5 text-slate-800 placeholder-slate-400 focus:outline-none"
                disabled={isLoading}
              />

              <button
                type="submit"
                disabled={(!inputQuery.trim() && !pendingAttachment) || isLoading}
                className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-emerald-800 text-white shadow-sm transition hover:bg-emerald-700 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-emerald-700 disabled:cursor-not-allowed disabled:opacity-40"
                aria-label={isLoading ? "Sending message" : "Send message"}
              >
                <Send className="h-4 w-4" aria-hidden="true" />
              </button>
            </div>
            <p className="mt-2 px-1 text-[11px] text-slate-500">
              {pendingAttachment ? "Attachment included · 20 MB maximum" : "Enter to send · Shift + Enter for a new line"}
            </p>
          </form>
        )}
      </div>
    </div>
  );
};
