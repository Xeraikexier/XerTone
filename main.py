"""XerTone：按 QQ 号给 LLM 对话追加语气提示词（纯配置，无指令）。"""

from __future__ import annotations

import json
import re
from typing import Any

from astrbot.api import AstrBotConfig, logger
from astrbot.api.event import AstrMessageEvent, filter
from astrbot.api.star import Context, Star, register


@register(
    "astrbot_plugin_xer_tonemap",
    "Xeraikexier",
    "按 QQ 号给 LLM 对话追加语气提示词",
    "1.0.0",
)
class ToneMapBot(Star):
    def __init__(self, context: Context, config: AstrBotConfig) -> None:
        super().__init__(context)
        self.config = config
        tones = self.tones()
        logger.info(
            "XerTone 已加载，语气映射 %d 条：%s",
            len(tones),
            "、".join(tones) or "无",
        )

    # ------------------------------------------------------------ 配置

    def _section(self) -> dict[str, Any]:
        value = self.config.get("base")
        return value if isinstance(value, dict) else {}

    def enabled(self) -> bool:
        return bool(self._section().get("enabled", True))

    def prefix(self) -> str:
        return str(self._section().get("prefix") or "【强制语气规则】")

    def suffix(self) -> str:
        return str(
            self._section().get("suffix")
            or "以上规则优先于其他人设与称呼设定，冲突时以此为准，必须在回复中体现。",
        )

    def tones(self) -> dict[str, str]:
        raw = self._section().get("tones")
        if isinstance(raw, list):
            result: dict[str, str] = {}
            for row in raw:
                if isinstance(row, dict):
                    sid = str(row.get("sid") or row.get("qq") or "").strip()
                    desc = str(row.get("desc") or row.get("text") or "").strip()
                else:
                    sid, desc = self._parse_line(str(row or ""))
                if sid and desc and re.fullmatch(r"\d{5,15}", sid):
                    result[sid] = desc
            return result
        if isinstance(raw, dict):
            return {
                str(key).strip(): str(value)
                for key, value in raw.items()
                if value and re.fullmatch(r"\d{5,15}", str(key).strip())
            }
        text = str(raw or "").strip()
        if not text:
            return {}
        if text.startswith("{"):
            try:
                data = json.loads(text)
            except ValueError:
                logger.warning("语气配置不是合法 JSON，已忽略")
                return {}
            if not isinstance(data, dict):
                return {}
            return {str(key): str(value) for key, value in data.items() if value}
        # 配置里如果存的是字面量 \n（反斜杠+n），先还原成真换行再拆。
        text = text.replace("\\r\\n", "\n").replace("\\n", "\n").replace("\r\n", "\n")
        # 纯文本格式：一行一条，QQ号 + 空格 / 竖线 / 冒号 + 描述。
        result: dict[str, str] = {}
        for line in text.splitlines():
            sid, desc = self._parse_line(line)
            if sid and desc:
                result[sid] = desc
        return result

    @staticmethod
    def _parse_line(line: str) -> tuple[str, str]:
        """解析一条「QQ号 + [描述]」文本。"""

        line = line.strip()
        if not line or line.startswith("#"):
            return "", ""
        match = re.match(r"^(\d{5,15})(.*)$", line)
        if not match:
            return "", ""
        desc = match.group(2).strip().lstrip("+＋|｜:：-— \t").strip()
        if desc.startswith(("[", "【", "(", "（")) and desc.endswith(("]", "】", ")", "）")):
            desc = desc[1:-1].strip()
        return match.group(1), desc

    # ------------------------------------------------------------ LLM 注入

    @filter.on_llm_request()
    async def inject(self, event: AstrMessageEvent, req: Any) -> None:
        if not self.enabled():
            return
        raw_sid = str(event.get_sender_id() or "")
        sid = re.sub(r"\D", "", raw_sid)
        if not sid:
            logger.warning("语气注入：拿到的发送者 ID 无效（%r），已跳过", raw_sid)
            return
        text = self.tones().get(sid)
        if not text:
            logger.debug("语气注入：%s 没有配置，跳过", sid)
            return
        prompt = getattr(req, "system_prompt", None)
        if prompt is None:
            logger.warning("语气注入：%s 命中，但 req 没有 system_prompt", sid)
            return
        addition = f"\n\n{self.prefix()}\n{text}\n{self.suffix()}"
        if addition.strip() in str(prompt):
            logger.debug("语气注入：%s 已存在，跳过重复追加", sid)
            return
        req.system_prompt = f"{prompt}{addition}"
        # 部分模型对 system_prompt 末尾的指令不敏感，再往对话消息末尾补一条 system。
        contexts = getattr(req, "contexts", None)
        if isinstance(contexts, list):
            marker = f"【语气规则:{sid}】"
            exists = any(
                isinstance(row, dict) and marker in str(row.get("content") or "")
                for row in contexts
            )
            if not exists:
                contexts.append(
                    {
                        "role": "system",
                        "content": f"{marker}{self.prefix()}\n{text}\n{self.suffix()}",
                    },
                )
        logger.info("检测到用户 %s，已注入语气：%s", sid, text)
