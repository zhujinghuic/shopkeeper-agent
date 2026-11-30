"""
中间产物仓库

分析一次要跑十几条 SQL，每条可能几十行结果。全塞回上下文，模型既看不清也记不住，
token 还会线性上涨。所以约定：结果集落到这里，只把「摘要 + 编号」还给模型，
模型需要细节时再按编号取。

这也是 Deep Agents 那套 filesystem/context offload 的最小实现：
产物有 id、可回溯、可落盘，但不占用模型的上下文窗口。
"""

import json
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path


@dataclass
class Artifact:
    """一次工具调用的完整结果"""

    artifact_id: str
    # 工具名，例如 compare_periods / run_sql
    kind: str
    # 产生该结果时真正执行的 SQL，复盘靠它
    sql: str | None
    # 结构化结果；run_sql 是行列表，compare_periods 是分解结果
    payload: object
    # 调用目的，模型自己写的，用于把数字和问题对应起来
    purpose: str = ""
    row_count: int = 0
    created_at: str = field(
        default_factory=lambda: datetime.now().isoformat(timespec="seconds")
    )

    def as_dict(self) -> dict:
        return {
            "artifact_id": self.artifact_id,
            "kind": self.kind,
            "purpose": self.purpose,
            "sql": self.sql,
            "row_count": self.row_count,
            "created_at": self.created_at,
        }


class ArtifactStore:
    """一次分析内的产物集合，可选落盘

    落盘不是给线上用的，是为了事后回答「这条结论到底查了什么」。
    写盘失败不影响分析本身，所以这里把异常吞掉只留计数。
    """

    def __init__(self, run_id: str, base_dir: Path | None = None):
        self.run_id = run_id
        self.base_dir = base_dir
        self.items: dict[str, Artifact] = {}
        self._seq = 0

    def add(
        self,
        kind: str,
        payload: object,
        sql: str | None = None,
        purpose: str = "",
        row_count: int = 0,
    ) -> Artifact:
        """登记一份产物并返回它，调用方用 artifact.artifact_id 回传给模型"""

        self._seq += 1
        artifact_id = f"a{self._seq:02d}"
        artifact = Artifact(
            artifact_id=artifact_id,
            kind=kind,
            sql=sql,
            payload=payload,
            purpose=purpose,
            row_count=row_count,
        )
        self.items[artifact_id] = artifact
        self._dump(artifact)
        return artifact

    def get(self, artifact_id: str) -> Artifact | None:
        return self.items.get(artifact_id)

    def list(self) -> list[dict]:
        return [item.as_dict() for item in self.items.values()]

    def _dump(self, artifact: Artifact) -> None:
        """单份产物写一个 json 文件，目录按 run_id 分"""

        if not self.base_dir:
            return
        try:
            run_dir = Path(self.base_dir) / self.run_id
            run_dir.mkdir(parents=True, exist_ok=True)
            path = run_dir / f"{artifact.artifact_id}_{artifact.kind}.json"
            path.write_text(
                json.dumps(
                    {
                        **artifact.as_dict(),
                        "payload": artifact.payload,
                    },
                    ensure_ascii=False,
                    default=str,
                    indent=2,
                ),
                encoding="utf-8",
            )
        except Exception:
            # 落盘是增强能力，磁盘满/权限不足不该让一次分析失败
            return
