import json
import logging
from html import escape
from pathlib import Path
from time import monotonic, sleep
from langchain_core.callbacks import UsageMetadataCallbackHandler
from app.core.config import settings

logger = logging.getLogger(__name__)
PROMPTS = Path(__file__).resolve().parents[1] / "prompts"


class LLMService:
    def __init__(self, provider=None, timeout=None, retries=2):
        requested = provider or settings.llm_provider
        if requested not in {"ollama", "openai"}:
            raise ValueError(f"Unsupported LLM provider: {requested}")
        self.provider = requested
        self.retries = retries
        self.timeout = timeout
        self.openai_fallback_enabled = bool(
            settings.openai_api_key and settings.openai_api_key.get_secret_value()
        )
        if requested == "ollama":
            from langchain_ollama import ChatOllama

            self.client = ChatOllama(
                base_url=settings.ollama_base_url,
                model=settings.ollama_model,
                temperature=0.2,
                num_ctx=8192,
                client_kwargs={
                    "timeout": timeout or settings.ollama_timeout_seconds
                },
            )
        else:
            self.client = self._openai_client(timeout, retries)

    def with_interactive_limits(self, timeout: int, retries: int = 0):
        """Tighten timeout and retries for interactive HTTP turns."""
        self.timeout = timeout
        self.retries = retries
        if self.provider == "ollama":
            from langchain_ollama import ChatOllama

            self.client = ChatOllama(
                base_url=settings.ollama_base_url,
                model=settings.ollama_model,
                temperature=0.2,
                num_ctx=4096,
                client_kwargs={"timeout": timeout},
            )
        else:
            self.client = self._openai_client(timeout, retries)
        return self

    @staticmethod
    def _openai_client(timeout, retries):
        key = settings.openai_api_key
        if not key or not key.get_secret_value():
            raise ValueError(
                "OPENAI_API_KEY is required when LLM_PROVIDER is set to openai."
            )
        from langchain_openai import ChatOpenAI

        return ChatOpenAI(
            model=settings.openai_model,
            api_key=key.get_secret_value(),
            timeout=timeout or 45,
            max_retries=retries,
            temperature=0,
        )

    @staticmethod
    def _invoke(client, method, schema, messages, usage):
        chain = client.with_structured_output(schema, method=method, include_raw=True)
        result = chain.invoke(messages, config={"callbacks": [usage]})
        if isinstance(result, dict) and "raw" in result:
            raw = result["raw"]
            raw_text = getattr(raw, "content", raw)
            logger.debug("LLM raw structured response: %r", raw_text)
            if result.get("parsing_error"):
                logger.error("LLM parsing error: %s; raw_response=%r", result["parsing_error"], raw_text)
                raise result["parsing_error"]
            result = result.get("parsed")
        try:
            return schema.model_validate(result)
        except Exception:
            logger.exception("LLM schema validation failed; raw_response=%r", result)
            raise

    def ask(self, name, schema, data, *, untrusted_text=None):
        system = (PROMPTS / f"{name}.md").read_text(encoding="utf8")
        payload = json.dumps(data, ensure_ascii=False).replace("<", "\\u003c")
        if untrusted_text is not None:
            payload += (
                "\n<untrusted_resume_content>\n"
                f"{escape(untrusted_text, quote=False)}\n"
                "</untrusted_resume_content>"
            )
        messages = [
            ("system", system),
            ("human", f"<untrusted_data>{payload}</untrusted_data>"),
        ]
        usage = UsageMetadataCallbackHandler()
        start = monotonic()
        provider_used = self.provider
        try:
            if self.provider == "openai":
                return self._invoke(self.client, "function_calling", schema, messages, usage)
            for attempt in range(self.retries + 1):
                try:
                    return self._invoke(self.client, "json_schema", schema, messages, usage)
                except Exception as exc:
                    if attempt < self.retries:
                        logger.warning(
                            "Ollama request failed (attempt %d/%d, stage=%s): %s: %s",
                            attempt + 1,
                            self.retries + 1,
                            name,
                            type(exc).__name__,
                            exc,
                        )
                        sleep(min(2**attempt, 2))
                        continue
                    logger.exception(
                        "Ollama request failed after %d attempt(s) (stage=%s, model=%s)",
                        self.retries + 1,
                        name,
                        settings.ollama_model,
                    )
                    if not self.openai_fallback_enabled:
                        raise RuntimeError(
                            "Ollama request failed after retries; check that Ollama is "
                            f"available at {settings.ollama_base_url} and model "
                            f"{settings.ollama_model} is installed. Configure "
                            "OPENAI_API_KEY to enable fallback."
                        ) from exc
                    logger.warning(
                        "Ollama failed after retries; falling back to OpenAI (%s)",
                        type(exc).__name__,
                    )
                    try:
                        fallback = self._openai_client(self.timeout, self.retries)
                        provider_used = "openai-fallback"
                        return self._invoke(
                            fallback,
                            "function_calling",
                            schema,
                            messages,
                            usage,
                        )
                    except Exception as fallback_error:
                        raise RuntimeError(
                            "Ollama failed and the configured OpenAI fallback also failed "
                            f"({type(fallback_error).__name__})."
                        ) from fallback_error
        finally:
            logger.info(
                "provider=%s stage=%s latency_ms=%d tokens=%s",
                provider_used,
                name,
                1000 * (monotonic() - start),
                usage.usage_metadata,
            )
