from __future__ import annotations

from typing import AsyncGenerator, Optional
import uuid

from jarvis.kernel.config import Config
from jarvis.kernel.logging import get_logger
from jarvis.memory.memory import Memory
from jarvis.providers.base import ProviderMessage, ProviderRequest
from jarvis.providers.gateway import ProviderGateway
from jarvis.tools.executor import ToolExecutor, parse_tool_call, strip_tool_preamble
from jarvis.tools.registry import ToolRegistry

logger = get_logger("brain")

_SYSTEM_PROMPT = """You are {name}, a personal AI operating system.
You are direct, precise, and helpful. You do not pad responses with filler.
You speak in first person. You are not a chatbot — you are an operating system.
{memory_context}{tools_block}"""

_MAX_TOOL_ITERATIONS = 3


class Brain:
    def __init__(
        self,
        gateway: ProviderGateway,
        config: Config,
        memory: Optional[Memory] = None,
        tool_registry: Optional[ToolRegistry] = None,
        tool_executor: Optional[ToolExecutor] = None,
        planner=None,       # Optional[Planner] — avoids circular import
    ) -> None:
        self._gateway = gateway
        self._config = config
        self._memory = memory
        self._tool_registry = tool_registry
        self._tool_executor = tool_executor
        self._planner = planner

    async def _build_messages(self, user_text: str) -> list[ProviderMessage]:
        memory_block = ""
        if self._memory:
            ctx = await self._memory.build_context(user_text)
            if ctx.user_name or ctx.preferences_summary or ctx.recent_episodes:
                memory_block = "\n" + ctx.to_prompt_block()

        tools_block = ""
        if self._tool_registry and self._tool_registry.all():
            tools_block = "\n\n" + self._tool_registry.to_prompt_block()

        messages = [
            ProviderMessage(
                role="system",
                content=_SYSTEM_PROMPT.format(
                    name=self._config.persona_name,
                    memory_context=memory_block,
                    tools_block=tools_block,
                ).strip(),
            )
        ]

        if self._memory:
            for turn in self._memory.working.get_turns(limit=20):
                messages.append(ProviderMessage(role=turn.role, content=turn.content))

        messages.append(ProviderMessage(role="user", content=user_text))
        return messages

    async def _run_tool_loop(
        self, messages: list[ProviderMessage], first_reply: str, tool_name: str, args: dict
    ) -> str:
        """
        Continue tool-use loop from an already-parsed first tool call.
        Returns the final clean reply string (no TOOL_CALL lines, no preamble).
        """
        for _ in range(_MAX_TOOL_ITERATIONS):
            result = await self._tool_executor.execute(tool_name, args)
            result_text = (
                f"TOOL_RESULT: {tool_name}\n{result.output}"
                if result.success
                else f"TOOL_RESULT: {tool_name} ERROR\n{result.error}"
            )
            messages = messages + [
                ProviderMessage(role="assistant", content=first_reply),
                ProviderMessage(role="user", content=result_text),
            ]
            request = ProviderRequest(messages=messages, stream=False)
            response = await self._gateway.complete(request)
            first_reply = response.content

            parsed = parse_tool_call(first_reply) if self._tool_executor else None
            if parsed is None:
                return first_reply  # clean final answer
            tool_name, args = parsed

        # Max iterations reached — return whatever we have, stripped of tool syntax
        return strip_tool_preamble(first_reply)

    async def respond(self, user_text: str) -> dict:
        turn_id = str(uuid.uuid4())
        messages = await self._build_messages(user_text)

        if not self._gateway.has_any_provider():
            reply = self._keyword_fallback(user_text)
            if self._memory:
                await self._memory.record_turn(user_text, reply)
            return {"content": reply, "turn_id": turn_id, "provider": "keyword_fallback", "tokens": 0}

        request = ProviderRequest(messages=messages, stream=False)
        response = await self._gateway.complete(request)
        reply = response.content

        # Run tool loop only if a tool call is detected
        parsed = parse_tool_call(reply) if self._tool_executor else None
        if parsed is not None:
            tool_name, args = parsed
            reply = await self._run_tool_loop(messages, reply, tool_name, args)

        if self._memory:
            await self._memory.record_turn(user_text, reply)

        logger.info("brain_respond", turn_id=turn_id, provider=response.provider_name,
                    tokens=response.usage.total_tokens)
        return {
            "content": reply,
            "turn_id": turn_id,
            "provider": response.provider_name,
            "tokens": response.usage.total_tokens,
        }

    async def stream_respond(self, user_text: str) -> AsyncGenerator[str, None]:
        messages = await self._build_messages(user_text)

        if not self._gateway.has_any_provider():
            reply = self._keyword_fallback(user_text)
            if self._memory:
                await self._memory.record_turn(user_text, reply)
            yield reply
            return

        # --- Phase 5: planner path ---
        if self._planner is not None:
            try:
                needs = await self._planner.needs_plan(user_text)
            except Exception:
                needs = False

            if needs:
                logger.info("brain_planning", text=user_text[:60])
                plan = await self._planner.build_plan(user_text)
                full_reply: list[str] = []

                async for chunk in self._planner.execute_plan(plan):
                    full_reply.append(chunk)
                    yield chunk

                # Synthesise all step results into a final answer
                synthesis_context = self._planner.synthesise_results(plan)
                # Cap synthesis context to avoid exceeding provider token limits
                synthesis_context = synthesis_context[:3000]
                synth_messages = messages + [
                    ProviderMessage(
                        role="user",
                        content=(
                            f"Here are the results of the research/execution steps:\n\n"
                            f"{synthesis_context}\n\n"
                            f"Now provide a complete, coherent answer to the original request: {user_text}"
                        ),
                    )
                ]
                request = ProviderRequest(messages=synth_messages, stream=True)
                async for chunk in self._gateway.stream(request):
                    full_reply.append(chunk)
                    yield chunk

                assembled = "".join(full_reply)
                if self._memory:
                    await self._memory.record_turn(user_text, assembled)
                logger.info("brain_plan_complete", chars=len(assembled))
                return

        # --- existing tool / direct path ---
        # Check first response for tool calls (non-streaming pass)
        if self._tool_registry and self._tool_registry.all():
            request = ProviderRequest(messages=messages, stream=False)
            response = await self._gateway.complete(request)
            first_reply = response.content

            parsed = parse_tool_call(first_reply) if self._tool_executor else None
            if parsed is not None:
                tool_name, args = parsed
                # Run the full tool loop — returns clean final answer, no TOOL_CALL syntax
                final = await self._run_tool_loop(messages, first_reply, tool_name, args)
            else:
                # No tool call — strip any stray TOOL_CALL lines and stream directly
                final = "\n".join(
                    line for line in first_reply.splitlines()
                    if not line.startswith("TOOL_CALL:")
                ).strip()
                if not final:
                    # Model only output a tool call with no answer — fall through to streaming
                    request = ProviderRequest(messages=messages, stream=True)
                    full_reply = []
                    async for chunk in self._gateway.stream(request):
                        full_reply.append(chunk)
                        yield chunk
                    assembled = "".join(full_reply)
                    if self._memory:
                        await self._memory.record_turn(user_text, assembled)
                    return
            # Stream the clean answer word-by-word so the UI gets streaming behaviour
            full_reply = []
            for word in final.split(" "):
                chunk = word + " "
                full_reply.append(chunk)
                yield chunk
            if self._memory:
                await self._memory.record_turn(user_text, final.strip())
            logger.info("brain_stream_tool", tool=tool_name if parsed else "none")
            return

        # No tool call — normal streaming path
        request = ProviderRequest(messages=messages, stream=True)
        full_reply = []
        async for chunk in self._gateway.stream(request):
            full_reply.append(chunk)
            yield chunk

        assembled = "".join(full_reply)
        if self._memory:
            await self._memory.record_turn(user_text, assembled)
        logger.info("brain_stream_respond", chars=len(assembled))

    @staticmethod
    def _keyword_fallback(text: str) -> str:
        t = text.lower()
        if any(w in t for w in ["hello", "hi", "hey"]):
            return "Hello. No AI provider configured. Add a key to .env to activate full capabilities."
        if any(w in t for w in ["help", "what can you"]):
            return "I'm JARVIS. Running in fallback mode — add JARVIS_GROQ_API_KEY or JARVIS_GOOGLE_API_KEY to .env."
        if any(w in t for w in ["status", "health"]):
            return "Status: online. Provider: none configured. Mode: keyword fallback."
        return "No AI provider configured. Add a provider key to .env to enable full responses."
