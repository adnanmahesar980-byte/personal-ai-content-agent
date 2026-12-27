import json
import unicodedata
from typing import Any

import httpx

from app.api.errors import APIException
from app.config import AI_API_BASE_URL, AI_API_KEY, AI_MODEL, AI_PROVIDER


_CATEGORY_GUIDANCE = {
    "completion": (
        "Describe only the completed milestone identified in focus_change. Do not "
        "claim the whole project is complete unless evidence explicitly confirms it."
    ),
    "feature": (
        "Write about only the one meaningful change identified in focus_change. "
        "Explain what was built and why it matters only when supported by evidence."
    ),
    "progress": (
        "Write a concise post about only the meaningful change identified in "
        "focus_change. Never turn routine changes into an achievement."
    ),
}

_LANGUAGE_GUIDANCE = {
    "english": "Write in natural English using Latin script, not Hindi or Urdu.",
    "hindi": "Write in natural Hindi using Devanagari script, not English or Urdu.",
    "urdu": "Write in natural Urdu using Urdu script, not English or Devanagari.",
    "roman_urdu": (
        "Write in natural Roman Urdu: Urdu vocabulary in Latin script, not English."
    ),
}
_LANGUAGE_SCRIPT = {
    "english": "LATIN",
    "hindi": "DEVANAGARI",
    "urdu": "ARABIC",
    "roman_urdu": "LATIN",
}


class AIPostGenerator:
    def __init__(
        self,
        api_base_url: str = AI_API_BASE_URL,
        api_key: str = AI_API_KEY,
        model: str = AI_MODEL,
        provider: str = AI_PROVIDER,
        timeout_seconds: float = 40,
    ) -> None:
        self.api_base_url = api_base_url.rstrip("/")
        self.api_key = api_key
        self.model = model
        self.provider = provider
        self.timeout_seconds = timeout_seconds

    @property
    def configured(self) -> bool:
        return bool(self.api_base_url and self.api_key and self.model)

    def generate(
        self,
        analysis: dict[str, Any],
        category: str,
        user_context: str = "",
        output_language: str = "english",
        focus_change: dict[str, Any] | None = None,
    ) -> dict[str, str]:
        if not self.configured:
            raise APIException(
                503,
                "ai_provider_not_configured",
                "Configure AI_API_BASE_URL, AI_API_KEY, and AI_MODEL in .env first",
            )

        if output_language not in _LANGUAGE_GUIDANCE:
            raise APIException(
                422,
                "post_language_invalid",
                "Choose English, Hindi, Urdu, or Roman Urdu for the generated post",
            )

        if not focus_change:
            raise APIException(
                422,
                "meaningful_progress_required",
                "A newly detected meaningful project change is required to generate a draft",
            )

        evidence = self.evidence_for(
            analysis,
            user_context,
            output_language,
            focus_change,
        )
        provider_evidence = {
            **evidence,
            "focus_change": {
                "subject": focus_change["subject"],
                "changed_files": focus_change["changed_files"],
            },
        }
        request_body = {
            "model": self.model,
            "temperature": 0.4,
            "messages": [
                {
                    "role": "system",
                    "content": (
                        "You write technically accurate LinkedIn posts from evidence. "
                        "Never invent features, outcomes, statistics, challenges, lessons, "
                        "next steps, or the user's role. Omit challenges and next steps "
                        "unless the evidence or user-confirmed context directly supports "
                        "them. If the evidence is not enough, return one or more concise "
                        "clarification questions and leave content empty. "
                        f"Write the title, post content, and any clarification questions "
                        f"in {_LANGUAGE_GUIDANCE[output_language]} "
                        "regardless of the language used in the user-confirmed context. "
                        "Use a professional, concise LinkedIn style. Briefly cover what "
                        "was built and why it matters when supported; do not force headings "
                        "or fill space with generic daily progress. "
                        "Keep technology names, product names, and code identifiers in "
                        "their original form when appropriate. "
                        "Avoid generic introductions, excessive hashtags, and emojis. "
                        "Return only a JSON object with string fields title and content "
                        "and a string-array field questions. Keep the copy-ready content "
                        "under 3000 characters and include only a few relevant hashtags."
                    ),
                },
                {
                    "role": "user",
                    "content": (
                        f"Category: {category}\n"
                        f"Instructions: {_CATEGORY_GUIDANCE[category]}\n"
                        "Verified project evidence follows as JSON:\n"
                        f"{json.dumps(provider_evidence, ensure_ascii=True)}"
                    ),
                },
            ],
            "response_format": {"type": "json_object"},
        }
        try:
            response = httpx.post(
                f"{self.api_base_url}/chat/completions",
                headers={"Authorization": f"Bearer {self.api_key}"},
                json=request_body,
                timeout=self.timeout_seconds,
            )
            response.raise_for_status()
        except httpx.TimeoutException as error:
            raise APIException(
                504,
                "ai_provider_timeout",
                "The AI provider did not respond in time",
            ) from error
        except httpx.HTTPError as error:
            raise APIException(
                502,
                "ai_provider_request_failed",
                "The configured AI provider request failed",
            ) from error

        try:
            payload = response.json()
            response_content = payload["choices"][0]["message"]["content"]
            generated = json.loads(response_content)
        except (KeyError, IndexError, TypeError, json.JSONDecodeError, ValueError) as error:
            raise APIException(
                502,
                "ai_provider_response_invalid",
                "The AI provider returned an invalid post response",
            ) from error

        if not isinstance(generated, dict):
            raise APIException(
                502,
                "ai_provider_response_invalid",
                "The AI provider returned an invalid post response",
            )
        title = generated.get("title")
        content = generated.get("content")
        questions = generated.get("questions", [])
        if (
            not isinstance(title, str)
            or not isinstance(content, str)
            or not isinstance(questions, list)
            or any(not isinstance(question, str) for question in questions)
        ):
            raise APIException(
                502,
                "ai_provider_response_invalid",
                "The AI provider returned an invalid post response",
            )
        if questions and not any(
            unicodedata.name(character, "").startswith(
                _LANGUAGE_SCRIPT[output_language]
            )
            for character in " ".join(questions)
        ):
            raise APIException(
                502,
                "ai_post_language_mismatch",
                "The AI provider did not use the selected writing script. Try generating the post again.",
            )
        if questions or not title.strip() or not content.strip():
            message = "More project information is needed before a factual post can be generated."
            if questions:
                message += " " + " ".join(questions[:5])
            raise APIException(422, "post_needs_more_evidence", message)
        if len(content) > 3000:
            raise APIException(
                502,
                "ai_post_too_long",
                "The generated post exceeded LinkedIn's configured draft limit",
            )
        if not all(
            any(
                unicodedata.name(character, "").startswith(
                    _LANGUAGE_SCRIPT[output_language]
                )
                for character in text
            )
            for text in (title, content)
        ):
            raise APIException(
                502,
                "ai_post_language_mismatch",
                "The AI provider did not use the selected writing script. Try generating the post again.",
            )
        return {"title": title.strip()[:160], "content": content.strip()}

    @staticmethod
    def evidence_for(
        analysis: dict[str, Any],
        user_context: str = "",
        output_language: str = "english",
        focus_change: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        focus_changes = [focus_change] if focus_change else analysis["recent_changes"]
        changes: list[dict[str, Any]] = []
        for change in focus_changes:
            change_evidence: dict[str, Any] = {
                "subject": change["subject"],
                "changed_files": change["changed_files"],
            }
            diff_stats = change.get("diff_stats")
            if isinstance(diff_stats, dict):
                change_evidence["diff_stats"] = {
                    key: value
                    for key, value in diff_stats.items()
                    if key in {"files_changed", "insertions", "deletions"}
                    and isinstance(value, int)
                    and value >= 0
                }
            changes.append(change_evidence)
        focus = (
            {
                "commit_hash": focus_change["commit_hash"],
                "subject": focus_change["subject"],
                "changed_files": focus_change["changed_files"],
                "diff_stats": focus_change.get("diff_stats"),
            }
            if focus_change
            else None
        )
        return {
            "project_name": analysis["project_name"],
            "summary": analysis["summary"],
            "technologies": analysis["technologies"],
            "architecture": analysis["architecture"],
            "recent_commits": [focus_change["subject"]]
            if focus_change
            else analysis["recent_commits"],
            "recent_changes": changes,
            "milestones": [focus_change["subject"]]
            if focus_change
            else analysis["milestones"],
            "user_confirmed_context": user_context.strip(),
            "output_language": output_language,
            "focus_change": focus,
        }
