/**
 * 聊天消息组件
 * 用户消息为右侧圆角气泡，助手消息为左侧无边框内容流
 *
 * 同一个组件要渲染两种回答：
 *   单链路问数  → 一段说明 + 结果表格 + SQL 折叠
 *   多步分析    → 结论 + 报告卡片（前提/主因/证据/建议/局限）+ 取数轨迹折叠
 */
import { useState } from "react";
import {
  AlertTriangle,
  Check,
  CircleHelp,
  Copy,
  CornerDownRight,
  Lightbulb,
  ListChecks,
  Quote,
  ShieldAlert,
  Sparkles,
  Wrench,
} from "lucide-react";
import { ResultTable } from "./ResultTable";
import { StepRail } from "./StepRail";
import { cn, copyText, formatTime } from "../lib/format";
import type { AnalysisReport, AnalysisTraceItem, ChatMessage } from "../types/agent";

/** 复制按钮：点完给一个短反馈，避免用户不知道有没有复制上 */
function CopyButton({
  text,
  label,
  className,
}: {
  text: string;
  label: string;
  className?: string;
}) {
  const [state, setState] = useState<"idle" | "done" | "fail">("idle");

  const run = async () => {
    const ok = await copyText(text);
    setState(ok ? "done" : "fail");
    window.setTimeout(() => setState("idle"), 1800);
  };

  return (
    <button
      type="button"
      onClick={run}
      className={cn(
        "inline-flex items-center gap-1 rounded-md px-1.5 py-1 text-[11px] transition",
        state === "fail"
          ? "text-danger"
          : state === "done"
            ? "text-brand"
            : "text-muted hover:bg-brandSoft hover:text-brand",
        className,
      )}
      title={`${label}到剪贴板`}
      aria-label={label}
    >
      {state === "done" ? (
        <Check className="h-3.5 w-3.5" aria-hidden="true" />
      ) : (
        <Copy className="h-3.5 w-3.5" aria-hidden="true" />
      )}
      {state === "done" ? "已复制" : state === "fail" ? "复制失败" : label}
    </button>
  );
}

/** 报告里的一个小节标题 + 内容 */
function ReportSection({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <div>
      <div className="text-[11px] font-medium tracking-wide text-muted/80">{title}</div>
      <div className="mt-1.5 space-y-1.5">{children}</div>
    </div>
  );
}

/** 多步分析的结构化报告
 *
 * 结论本身已经在正文里渲染，这里只补「怎么得出的」：
 * 前提是否成立、主因、证据、建议、数据局限。
 */
function ReportCard({ report }: { report: AnalysisReport }) {
  const drivers = report.drivers ?? [];
  const suggestions = report.suggestions ?? [];
  const caveats = report.caveats ?? [];

  const isEmpty =
    report.premise_holds !== false &&
    drivers.length === 0 &&
    report.evidence.length === 0 &&
    suggestions.length === 0 &&
    caveats.length === 0;

  if (isEmpty) return null;

  return (
    <section className="mt-4 space-y-3.5 rounded-2xl border border-line bg-surface px-4 py-3.5">
      {report.premise_holds === false && (
        <div className="rounded-xl bg-brandSoft px-3 py-2.5">
          <div className="inline-flex items-center gap-1.5 text-[11.5px] font-medium text-brand">
            <AlertTriangle className="h-3 w-3" aria-hidden="true" />
            前提不成立
          </div>
          {report.premise_note && (
            <p className="mt-1 text-[13px] leading-6 text-ink/80">{report.premise_note}</p>
          )}
        </div>
      )}

      {drivers.length > 0 && (
        <ReportSection title="主要原因">
          {drivers.map((driver, index) => (
            <div key={`${driver.factor}-${index}`} className="flex items-start gap-1.5">
              <span className="mt-0.5 shrink-0 text-[11px] tabular-nums text-muted/60">
                {index + 1}.
              </span>
              <p className="text-[13.5px] leading-6 text-ink/85">
                {driver.factor}
                {driver.contribution && (
                  <span className="ml-1.5 text-[12px] text-muted">{driver.contribution}</span>
                )}
              </p>
            </div>
          ))}
        </ReportSection>
      )}

      {report.evidence.length > 0 && (
        <ReportSection title="证据">
          {report.evidence.map((item, index) => (
            <div key={`${item.finding}-${index}`} className="flex items-start gap-1.5">
              <Quote className="mt-1 h-3 w-3 shrink-0 text-muted/40" aria-hidden="true" />
              <p className="text-[13px] leading-6 text-ink/75">
                {item.finding}
                {item.artifact_id && (
                  <span className="ml-1.5 rounded bg-canvas px-1 py-0.5 font-mono text-[10.5px] text-muted">
                    {item.artifact_id}
                  </span>
                )}
              </p>
            </div>
          ))}
        </ReportSection>
      )}

      {suggestions.length > 0 && (
        <ReportSection title="改善建议">
          {suggestions.map((item, index) => (
            <div key={`${item}-${index}`} className="flex items-start gap-1.5">
              <Lightbulb className="mt-1 h-3 w-3 shrink-0 text-brand/60" aria-hidden="true" />
              <p className="text-[13px] leading-6 text-ink/80">{item}</p>
            </div>
          ))}
        </ReportSection>
      )}

      {caveats.length > 0 && (
        <ReportSection title="数据局限">
          {caveats.map((item, index) => (
            <div key={`${item}-${index}`} className="flex items-start gap-1.5">
              <span className="mt-2 h-1 w-1 shrink-0 rounded-full bg-muted/50" aria-hidden="true" />
              <p className="text-[12.5px] leading-6 text-muted">{item}</p>
            </div>
          ))}
        </ReportSection>
      )}
    </section>
  );
}

/** 工具参数统一成一行文本
 *
 * 后端正常给字符串，但旧版本回传的是对象。直接渲染对象会让整页白屏
 * （Objects are not valid as a React child），所以这里兜一层。
 */
function formatArgs(args: AnalysisTraceItem["args"]) {
  if (args == null) return "";
  if (typeof args === "string") return args;
  return Object.entries(args)
    .map(([key, value]) => `${key}=${String(value)}`)
    .join("  ");
}

/** 取数轨迹：默认折叠，需要核对结论来源时展开 */
function TraceList({ trace }: { trace: AnalysisTraceItem[] }) {
  if (trace.length === 0) return null;

  return (
    <details className="mt-3">
      <summary className="flex w-fit cursor-pointer list-none items-center gap-1 text-[12px] text-muted transition hover:text-brand">
        <ListChecks className="h-3.5 w-3.5" aria-hidden="true" />
        本次分析的 {trace.length} 次取数
      </summary>
      <div className="mt-2 space-y-1.5">
        {trace.map((item, index) => {
          const argsText = formatArgs(item.args);
          return (
            <div
              key={`${item.name}-${index}`}
              className="rounded-xl border border-line bg-canvas px-3 py-2"
            >
              <div className="flex items-center gap-1.5">
                <Wrench
                  className={cn("h-3 w-3", item.ok ? "text-success" : "text-danger")}
                  aria-hidden="true"
                />
                <span className="font-mono text-[11.5px] text-ink/70">{item.name}</span>
                {argsText && (
                  <span className="truncate text-[11px] text-muted/70">{argsText}</span>
                )}
              </div>
              <p className="mt-1 whitespace-pre-wrap text-[12px] leading-5 text-ink/70">
                {item.summary}
              </p>
            </div>
          );
        })}
      </div>
    </details>
  );
}

export function MessageBubble({ message }: { message: ChatMessage }) {
  const isUser = message.role === "user";

  if (isUser) {
    return (
      <article className="flex animate-fade-in justify-end">
        <div className="max-w-[82%] whitespace-pre-wrap rounded-3xl rounded-tr-md bg-brandSoft px-4 py-2.5 text-[15px] leading-7 text-ink">
          {message.content}
        </div>
      </article>
    );
  }

  return (
    <article className="group flex animate-fade-in gap-3">
      <div className="mt-0.5 grid h-8 w-8 shrink-0 place-items-center rounded-xl bg-gradient-to-br from-brand to-[#7B8CFF] text-white shadow-soft">
        <Sparkles className="h-4 w-4" aria-hidden="true" />
      </div>

      <div className="min-w-0 flex-1">
        {message.rewritten?.fromHistory && (
          <div className="mb-2 flex items-start gap-1.5 text-[12px] leading-5 text-muted">
            <CornerDownRight className="mt-1 h-3 w-3 shrink-0" aria-hidden="true" />
            <span>
              结合上文理解为：<span className="text-ink/70">{message.rewritten.query}</span>
            </span>
          </div>
        )}

        {message.clarify && (
          <div className="mb-2 inline-flex items-center gap-1.5 rounded-full bg-brandSoft px-2.5 py-1 text-[11px] font-medium text-brand">
            <CircleHelp className="h-3 w-3" aria-hidden="true" />
            需要你补充一下
          </div>
        )}

        {message.rejected && (
          <div className="mb-2 inline-flex items-center gap-1.5 rounded-full bg-danger/10 px-2.5 py-1 text-[11px] font-medium text-danger">
            <ShieldAlert className="h-3 w-3" aria-hidden="true" />
            只支持查询
          </div>
        )}

        <div
          className={cn(
            "whitespace-pre-wrap text-[15px] leading-7",
            message.status === "streaming" ? "text-muted" : "text-ink",
          )}
        >
          {message.content}
        </div>

        {message.error && (
          <div className="mt-3 rounded-xl border border-danger/20 bg-danger/5 px-3.5 py-2.5 text-[13px] leading-6 text-danger">
            {message.error}
          </div>
        )}

        <StepRail steps={message.steps} />
        {message.result !== undefined && <ResultTable data={message.result} />}
        {message.report && <ReportCard report={message.report} />}
        {message.trace && <TraceList trace={message.trace} />}

        {message.sql && (
          // 折叠展示：默认收起，保持页面干净，需要核对口径时再展开
          <details className="mt-3">
            <summary className="w-fit cursor-pointer list-none text-[12px] text-muted transition hover:text-brand">
              查看本轮生成的 SQL
            </summary>
            <div className="mt-2 overflow-hidden rounded-xl border border-line bg-canvas">
              <div className="flex items-center justify-between border-b border-line/70 px-2 py-1">
                <span className="pl-1 text-[11px] tracking-wide text-muted/60">SQL</span>
                <CopyButton text={message.sql} label="复制 SQL" />
              </div>
              <pre className="max-h-64 overflow-auto px-3.5 py-3 text-[12px] leading-6 text-ink/80">
                {message.sql}
              </pre>
            </div>
          </details>
        )}

        <div className="mt-2.5 flex items-center gap-1 text-[11px] text-muted/70">
          <span>{formatTime(message.createdAt)}</span>
        </div>
      </div>
    </article>
  );
}
