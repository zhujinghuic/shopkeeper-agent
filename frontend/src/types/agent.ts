/**
 * 智能体类型定义
 * 定义问数智能体前端使用的 SSE 事件、流程步骤和聊天消息类型
 */
export type ProgressStatus = "running" | "success" | "error";

/**
 * 提问模式，由用户在前端选择后原样传给后端
 * query    单链路问数：一次 SQL，秒级返回
 * analysis 多步分析：多次取数后给结论，通常 1~2 分钟
 */
export type AskMode = "query" | "analysis";

export type ProgressEvent = {
  type: "progress";
  step: string;
  status: ProgressStatus;
};

export type ResultEvent = {
  type: "result";
  data: unknown;
  /** 本轮实际执行的 SQL，多轮问数时用户可以确认改了哪些条件 */
  sql?: string;
};

export type ErrorEvent = {
  type: "error";
  message: string;
};

/** 会话编号事件：首次请求由后端生成，前端后续请求沿用 */
export type SessionEvent = {
  type: "session";
  session_id: string;
};

/** 追问改写事件：from_history 为 true 表示结合了上文 */
export type RewriteEvent = {
  type: "rewrite";
  query: string;
  from_history: boolean;
};

/** 澄清事件：关键口径缺失时不再硬生成 SQL，而是反问一句 */
export type ClarifyEvent = {
  type: "clarify";
  question: string;
  slots?: string[];
};

/** 拒绝事件：问数只读，删除/更新/导出类请求在改写阶段就被挡下 */
export type RejectEvent = {
  type: "reject";
  reason: string;
};

/* ---------------- 以下为复杂分析链路（/api/ask 分流后）的事件 ---------------- */

/** 模式事件：告诉前端这一轮走的是多步分析，附带轮数上限 */
export type ModeEvent = {
  type: "mode";
  mode: "analysis";
  max_steps: number;
};

/** 分析轮次事件：第 index 轮（不是具体环节名，分析链路的步骤由模型现场决定） */
export type StepEvent = {
  type: "step";
  index: number;
  max_steps: number;
};

/** 过程提示：预算不足、模型没调工具等运行时说明 */
export type NoticeEvent = {
  type: "notice";
  message: string;
};

/** 工具调用事件：一次取数动作及其结果摘要 */
export type ToolEvent = {
  type: "tool";
  name: string;
  /** 后端压成一行短文本；旧版本回传的是对象，渲染前必须统一成字符串 */
  args?: string | Record<string, unknown>;
  ok: boolean;
  summary: string;
  artifact_id?: string;
};

/** 一条分析证据，artifact_id 能指回落盘的结果集 */
export type AnalysisEvidence = {
  finding: string;
  artifact_id?: string;
  tool?: string;
  value?: string;
};

/** 一条归因主因 */
export type AnalysisDriver = {
  factor: string;
  contribution?: string;
  evidence_ref?: string;
};

/** 分析报告结构，与后端 submit_report 的入参一致 */
export type AnalysisReport = {
  conclusion: string;
  /** 用户描述的现象是否被数据证实；为 false 时结论是「前提不成立」 */
  premise_holds: boolean;
  premise_note?: string;
  evidence: AnalysisEvidence[];
  drivers?: AnalysisDriver[];
  suggestions?: string[];
  caveats?: string[];
};

/** 报告事件：分析结束时的结构化结论 */
export type ReportEvent = {
  type: "report";
  data: AnalysisReport;
  steps: number;
  tool_calls: number;
};

/** 结束事件 */
export type DoneEvent = {
  type: "done";
  steps: number;
  tool_calls: number;
  report_ok: boolean;
};

export type AgentEvent =
  | ProgressEvent
  | ResultEvent
  | ErrorEvent
  | SessionEvent
  | RewriteEvent
  | ClarifyEvent
  | RejectEvent
  | ModeEvent
  | StepEvent
  | NoticeEvent
  | ToolEvent
  | ReportEvent
  | DoneEvent;

export type StepState = {
  step: string;
  status: ProgressStatus;
  updatedAt: number;
};

export type ChatMessage = {
  id: string;
  role: "user" | "assistant";
  content: string;
  createdAt: number;
  status?: "streaming" | "done" | "error";
  steps?: StepState[];
  result?: unknown;
  error?: string;
  /** 本轮实际执行的 SQL */
  sql?: string;
  /** 结合上文改写后的完整问题 */
  rewritten?: { query: string; fromHistory: boolean };
  /** 这条助手消息是在向用户确认口径 */
  clarify?: boolean;
  /** 这条助手消息是在说明请求超出只读范围 */
  rejected?: boolean;
  /** 多步分析产出的结构化报告；有它时页面渲染报告卡片而不是纯文本 */
  report?: AnalysisReport;
  /** 分析过程中的工具调用轨迹，折叠展示，用来说明结论是怎么查出来的 */
  trace?: AnalysisTraceItem[];
};

/** 工具调用轨迹的一条记录 */
export type AnalysisTraceItem = {
  name: string;
  args?: string | Record<string, unknown>;
  ok: boolean;
  summary: string;
};
