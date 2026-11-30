/**
 * 渲染兜底
 * React 里任何一处渲染抛错都会卸载整棵树，表现就是整页白屏、连输入框都没了。
 * 包一层之后错误会留在页面上，至少能看到原因并重新加载。
 */
import { Component, type ErrorInfo, type ReactNode } from "react";

type Props = { children: ReactNode };
type State = { message: string };

export class ErrorBoundary extends Component<Props, State> {
  state: State = { message: "" };

  static getDerivedStateFromError(error: unknown): State {
    return { message: error instanceof Error ? error.message : String(error) };
  }

  componentDidCatch(error: Error, info: ErrorInfo) {
    // 留在控制台方便排查，页面上只给一句人话
    console.error("[render]", error, info.componentStack);
  }

  render() {
    if (!this.state.message) return this.props.children;

    return (
      <div className="flex h-dvh flex-col items-center justify-center gap-3 px-6 text-center">
        <p className="text-[15px] font-medium text-ink">页面渲染出错了</p>
        <p className="max-w-lg text-[13px] leading-6 text-muted">{this.state.message}</p>
        <button
          type="button"
          onClick={() => window.location.reload()}
          className="mt-1 rounded-lg border border-line bg-surface px-3 py-1.5 text-[12.5px] text-ink transition hover:border-brand/40 hover:text-brand"
        >
          重新加载
        </button>
      </div>
    );
  }
}
