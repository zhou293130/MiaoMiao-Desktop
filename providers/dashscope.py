from __future__ import annotations

import logging
import time

from .base import BaseVideoProvider
from .types import GenerationInput, ProviderError


logger = logging.getLogger("meomeo.providers")


class DashScopeProvider(BaseVideoProvider):
    """阿里云百炼 / 通义万相（千问同厂）异步图生视频适配器。

    支持：
    - wan2.2-i2v-flash（480P 约 0.5 元/5秒，极速省钱无声版）
    - wan2.5-i2v-preview（480P 约 1.5 元/5秒，支持原生同步声音）
    - wan2.6-i2v-flash（720P 轻量高速版，支持可选有声）
    """

    provider_id = "dashscope"

    def generate(self, request: GenerationInput) -> str:
        if not request.images:
            raise ProviderError("通义万相图生视频至少需要一张正面照片。", code="missing_first_frame", status_code=400)

        model_id = request.model_id.strip()
        is_wan26 = model_id.startswith("wan2.6")
        is_wan25 = model_id.startswith("wan2.5")

        allowed_res = {"720P", "1080P"} if is_wan26 else {"480P", "720P", "1080P"}
        resolution = request.resolution.upper() if request.resolution else ("720P" if is_wan26 else "480P")
        if resolution not in allowed_res:
            resolution = "720P" if is_wan26 else "480P"

        duration = request.duration if request.duration in {5, 10} else 5
        parameters: dict[str, object] = {
            "resolution": resolution,
            "duration": duration,
            "prompt_extend": True,
            "watermark": False,
        }
        if is_wan25 or is_wan26:
            parameters["audio"] = bool(request.generate_audio)

        payload = {
            "model": model_id,
            "input": {
                "prompt": request.prompt,
                "img_url": self.image_to_data_url(request.images[0]),
            },
            "parameters": parameters,
        }
        endpoint = f"{self.base_url}/api/v1/services/aigc/video-generation/video-synthesis"
        result = self.request_json(
            "POST",
            endpoint,
            api_key=request.api_key,
            headers={"X-DashScope-Async": "enable"},
            json=payload,
            timeout=90,
        )
        output = result.get("output") or {}
        task_id = str(output.get("task_id") or "").strip()
        if not task_id:
            code = str(result.get("code") or "")
            msg = str(result.get("message") or "阿里云百炼没有返回任务编号，请检查 Key 和余额后重试。")
            raise ProviderError(self._friendly_error(code, msg), code="missing_task_id", status_code=422)
        return self._wait_for_video(task_id, request.api_key)

    def _wait_for_video(self, task_id: str, api_key: str) -> str:
        deadline = time.monotonic() + 15 * 60
        query_url = f"{self.base_url}/api/v1/tasks/{task_id}"
        while time.monotonic() < deadline:
            result = self.request_json(
                "GET",
                query_url,
                api_key=api_key,
                timeout=45,
            )
            output = result.get("output") or {}
            status = str(output.get("task_status") or "").upper()
            if status == "SUCCEEDED":
                video_url = str(output.get("video_url") or "").strip()
                if video_url:
                    return video_url
                raise ProviderError("通义万相任务已完成，但没有返回视频地址。", code="missing_video_url")
            if status in {"FAILED", "CANCELED", "CANCELLED", "UNKNOWN"}:
                raw_code = str(output.get("code") or result.get("code") or "")
                raw_msg = str(output.get("message") or result.get("message") or "")
                logger.warning(
                    "通义万相任务失败：task_id=%s status=%s code=%s raw_message=%s",
                    task_id,
                    status,
                    raw_code,
                    raw_msg,
                )
                raise ProviderError(
                    self._friendly_error(raw_code, raw_msg),
                    code="generation_failed",
                    status_code=422,
                )
            self.sleep(8)
        raise ProviderError("通义万相生成时间过长，请稍后在阿里云百炼控制台查看任务。", code="generation_timeout", status_code=504)

    @staticmethod
    def _friendly_error(raw_code: str, raw_message: str) -> str:
        combined = f"{raw_code} {raw_message}".lower()
        if any(k in combined for k in ("invalidapikey", "unauthorized", "invalid api-key", "accessdenied")):
            return "API Key 无效或未开通通义万相权限，请到阿里云百炼控制台检查。"
        if any(k in combined for k in ("arrearage", "insufficient", "quota", "余额", "欠费")):
            return "阿里云百炼账户余额不足或额度已用完，请前往控制台充值后再试。"
        if any(k in combined for k in ("datainspectionfailed", "inappropriate", "sensitive", "审核")):
            return "图片或动作描述可能触发内容审核，请换一张照片或微调提示词后重试。"
        return raw_message or "通义万相视频生成失败，请调整图片或提示词后重试。"
