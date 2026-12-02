from __future__ import annotations

import asyncio
import base64
import uuid
from contextlib import asynccontextmanager
from typing import Optional

from fastapi import FastAPI, UploadFile, WebSocket, WebSocketDisconnect, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from jarvis.agents.implementations.code import CodeAgent
from jarvis.agents.implementations.research import ResearchAgent
from jarvis.agents.registry import AgentRegistry
from jarvis.agents.system import AgentSystem
from jarvis.brain.brain import Brain
from jarvis.kernel.config import Config, get_config
from jarvis.kernel.lifecycle import Phase, get_lifecycle
from jarvis.kernel.logging import configure_logging, get_logger
from jarvis.memory.db import init_db
from jarvis.memory.memory import build_memory
from jarvis.perception.base import ContentType, PerceptionInput, PerceptionSource
from jarvis.perception.document import validate_upload, extract_text
from jarvis.perception.router import PerceptionRouter
from jarvis.planner.planner import Planner
from jarvis.providers.factory import build_gateway
from jarvis.tools.factory import build_tools
from jarvis.transport.cors import is_origin_allowed
from jarvis.transport.protocol import InboundMessage, MessageType, OutboundMessage

logger = get_logger("transport.server")

_brain: Optional[Brain] = None
_config: Optional[Config] = None
_perception_router: Optional[PerceptionRouter] = None


@asynccontextmanager
async def lifespan(app: FastAPI):
    global _brain, _config, _perception_router

    _config = get_config()
    configure_logging(_config.log_level)

    lifecycle = get_lifecycle()
    await lifecycle.boot()

    gateway = await build_gateway(_config)
    gateway.start_health_loop()

    await init_db(_config.db_path)
    memory = build_memory(_config.db_path)
    tool_registry, tool_executor = build_tools(_config)

    # Phase 5: agent system + planner
    agent_registry = AgentRegistry()
    agent_registry.register(ResearchAgent(gateway=gateway, tool_executor=tool_executor))
    agent_registry.register(CodeAgent(gateway=gateway))
    agent_system = AgentSystem(agent_registry)
    planner = Planner(gateway=gateway, agent_system=agent_system)

    _brain = Brain(
        gateway=gateway,
        config=_config,
        memory=memory,
        tool_registry=tool_registry,
        tool_executor=tool_executor,
        planner=planner,
    )

    _perception_router = PerceptionRouter(
        gateway=gateway,
        groq_api_key=_config.groq_api_key,
    )

    logger.info("jarvis_ready", host=_config.host, port=_config.port, phase=lifecycle.phase)
    yield

    gateway.stop_health_loop()
    await lifecycle.shutdown()
    logger.info("jarvis_shutdown")


def create_app() -> FastAPI:
    config = get_config()
    app = FastAPI(title="JARVIS", version="0.1.0", lifespan=lifespan,
                  docs_url=None, redoc_url=None)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=config.allowed_origins_list(),
        allow_credentials=False,
        allow_methods=["GET", "POST"],
        allow_headers=["Content-Type", "Accept"],
    )
    return app


app = create_app()


# ------------------------------------------------------------------
# Helpers
# ------------------------------------------------------------------

async def _stream_brain_response(
    ws: WebSocket,
    text: str,
    cancel_event: asyncio.Event,
) -> None:
    """Run Brain.stream_respond and send chunks/response over WebSocket."""
    lifecycle = get_lifecycle()
    await lifecycle.transition(Phase.THINKING)
    await ws.send_text(OutboundMessage(type=MessageType.PHASE, phase=Phase.THINKING).model_dump_json())

    assistant_turn_id = str(uuid.uuid4())
    logger.info("brain_request", turn_id=assistant_turn_id, text_preview=text[:80])
    full_reply: list[str] = []
    errored = False
    try:
        async for chunk in _brain.stream_respond(text):
            if cancel_event.is_set():
                logger.info("brain_cancelled", turn_id=assistant_turn_id)
                break
            full_reply.append(chunk)
            await ws.send_text(
                OutboundMessage(type=MessageType.CHUNK, text=chunk,
                                turn_id=assistant_turn_id).model_dump_json()
            )
    except Exception as e:
        logger.error("brain_error", turn_id=assistant_turn_id, error=str(e))
        await ws.send_text(
            OutboundMessage(type=MessageType.ERROR,
                            error="An error occurred processing your request").model_dump_json()
        )
        errored = True

    if not errored:
        logger.info("brain_response", turn_id=assistant_turn_id, chars=sum(len(c) for c in full_reply))
        await ws.send_text(
            OutboundMessage(type=MessageType.RESPONSE, text="".join(full_reply),
                            turn_id=assistant_turn_id).model_dump_json()
        )
    await lifecycle.transition(Phase.DORMANT)
    await ws.send_text(OutboundMessage(type=MessageType.PHASE, phase=Phase.DORMANT).model_dump_json())


# ------------------------------------------------------------------
# HTTP endpoints
# ------------------------------------------------------------------

@app.get("/health")
async def health():
    lifecycle = get_lifecycle()
    providers = _brain._gateway.stats() if _brain else []
    return {"status": "ok", "phase": lifecycle.phase, "providers": providers}


class ChatRequest(BaseModel):
    text: str


@app.post("/chat")
async def chat(req: ChatRequest):
    if not _brain:
        raise HTTPException(status_code=503, detail="JARVIS not ready")
    try:
        response = await _brain.respond(req.text)
        return {
            "content": response["content"],
            "turn_id": response["turn_id"],
            "provider": response["provider"],
            "tokens": response["tokens"],
        }
    except Exception as e:
        logger.error("chat_error", error=str(e), exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/upload")
async def upload_file(file: UploadFile, turn_id: Optional[str] = None):
    """
    Accept a file upload, extract text, and return normalized content.
    The frontend then sends the extracted text as a chat message.
    """
    if not _brain or not _perception_router:
        raise HTTPException(status_code=503, detail="JARVIS not ready")

    data = await file.read()
    filename = file.filename or "upload.bin"
    mime_type = file.content_type or "application/octet-stream"

    try:
        validate_upload(filename, len(data), mime_type)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))

    is_image = mime_type.startswith("image/")
    source = PerceptionSource.IMAGE if is_image else PerceptionSource.FILE
    content_type = ContentType.IMAGE if is_image else ContentType.DOCUMENT

    inp = PerceptionInput(
        source=source,
        content_type=content_type,
        content=data,
        session_id="http",
        turn_id=turn_id or str(uuid.uuid4()),
        user_authorized=True,
        metadata={"filename": filename, "mime_type": mime_type},
    )

    try:
        normalized_text = await _perception_router.route(inp)
    except Exception as e:
        logger.error("upload_perception_error", error=str(e))
        raise HTTPException(status_code=500, detail=str(e))

    return {"turn_id": inp.turn_id, "text": normalized_text, "source": source}


# ------------------------------------------------------------------
# WebSocket endpoint
# ------------------------------------------------------------------

@app.websocket("/ws")
async def websocket_endpoint(ws: WebSocket):
    origin = ws.headers.get("origin")
    config = get_config()

    logger.info("ws_connection_attempt", origin=origin)

    if not is_origin_allowed(origin, config):
        logger.warning("ws_rejected_origin", origin=origin)
        await ws.close(code=4003)
        return

    await ws.accept()
    lifecycle = get_lifecycle()
    logger.info("ws_connected", origin=origin)

    await ws.send_text(
        OutboundMessage(type=MessageType.PHASE, phase=lifecycle.phase).model_dump_json()
    )

    cancel_event = asyncio.Event()
    # Audio buffer: keyed by turn_id, accumulates base64-decoded chunks
    audio_buffers: dict[str, list[bytes]] = {}

    try:
        while True:
            raw = await ws.receive_text()
            try:
                msg = InboundMessage.model_validate_json(raw)
            except Exception:
                await ws.send_text(
                    OutboundMessage(type=MessageType.ERROR,
                                    error="Invalid message format").model_dump_json()
                )
                continue

            # ---- existing message types ----

            if msg.type == MessageType.PING:
                await ws.send_text(OutboundMessage(type=MessageType.PONG).model_dump_json())
                continue

            if msg.type == MessageType.CANCEL:
                cancel_event.set()
                cancel_event = asyncio.Event()
                continue

            if msg.type == MessageType.CHAT:
                if not msg.text or not _brain:
                    continue
                await _stream_brain_response(ws, msg.text, cancel_event)
                continue

            # ---- Phase 4: audio streaming ----

            if msg.type == MessageType.AUDIO_CHUNK:
                if not msg.turn_id or not msg.data:
                    continue
                if msg.turn_id not in audio_buffers:
                    audio_buffers[msg.turn_id] = []
                try:
                    chunk_bytes = base64.b64decode(msg.data)
                    audio_buffers[msg.turn_id].append(chunk_bytes)
                    logger.debug("audio_chunk", turn_id=msg.turn_id,
                                 chunk_bytes=len(chunk_bytes),
                                 total_chunks=len(audio_buffers[msg.turn_id]))
                except Exception as decode_err:
                    logger.warning("audio_chunk_decode_error", turn_id=msg.turn_id, error=str(decode_err))
                continue

            if msg.type == MessageType.AUDIO_END:
                if not msg.turn_id or msg.turn_id not in audio_buffers:
                    logger.warning("audio_end_no_buffer", turn_id=msg.turn_id)
                    continue
                if not _perception_router or not _brain:
                    continue

                audio_bytes = b"".join(audio_buffers.pop(msg.turn_id))
                logger.info("audio_end", turn_id=msg.turn_id, total_bytes=len(audio_bytes))

                if len(audio_bytes) == 0:
                    logger.warning("audio_end_empty", turn_id=msg.turn_id)
                    await ws.send_text(
                        OutboundMessage(type=MessageType.ERROR,
                                        error="No audio received — please try again").model_dump_json()
                    )
                    continue

                session_id = msg.metadata.get("session_id", "ws")

                inp = PerceptionInput(
                    source=PerceptionSource.VOICE,
                    content_type=ContentType.AUDIO,
                    content=audio_bytes,
                    session_id=str(session_id),
                    turn_id=msg.turn_id,
                    user_authorized=True,
                )

                try:
                    transcribed = await _perception_router.route(inp)
                    logger.info("stt_result", turn_id=msg.turn_id, text_preview=transcribed[:80])
                except Exception as e:
                    logger.error("stt_failed", turn_id=msg.turn_id, error=str(e))
                    await ws.send_text(
                        OutboundMessage(type=MessageType.ERROR,
                                        error=f"Transcription failed: {e}").model_dump_json()
                    )
                    continue

                if not transcribed.strip():
                    logger.warning("stt_empty_transcript", turn_id=msg.turn_id)
                    continue

                # Send final transcription to UI
                await ws.send_text(
                    OutboundMessage(type=MessageType.TRANSCRIPTION_FINAL,
                                    text=transcribed,
                                    turn_id=msg.turn_id).model_dump_json()
                )

                # Exactly one Brain request per spoken sentence
                logger.info("voice_brain_request", turn_id=msg.turn_id, text=transcribed[:80])
                await _stream_brain_response(ws, transcribed, cancel_event)
                continue

            # ---- Phase 4: vision query ----

            if msg.type == MessageType.VISION_QUERY:
                if not msg.data or not msg.turn_id or not _perception_router or not _brain:
                    continue

                try:
                    image_bytes = base64.b64decode(msg.data)
                except Exception:
                    await ws.send_text(
                        OutboundMessage(type=MessageType.ERROR,
                                        error="Invalid image data").model_dump_json()
                    )
                    continue

                mime_type = msg.metadata.get("mime_type", "image/jpeg")
                prompt = msg.metadata.get("prompt", "What do you see on the screen?")

                inp = PerceptionInput(
                    source=PerceptionSource.SCREEN,
                    content_type=ContentType.SCREENSHOT,
                    content=image_bytes,
                    session_id="ws",
                    turn_id=msg.turn_id,
                    user_authorized=True,
                    metadata={"mime_type": str(mime_type), "prompt": str(prompt)},
                )

                try:
                    description = await _perception_router.route(inp)
                except Exception as e:
                    await ws.send_text(
                        OutboundMessage(type=MessageType.ERROR,
                                        error=f"Vision failed: {e}").model_dump_json()
                    )
                    continue

                # Inject vision result into Brain as context
                vision_prompt = f"[Screen content]\n{description}\n\nUser asked: {prompt}"
                await _stream_brain_response(ws, vision_prompt, cancel_event)
                continue

            # ---- Phase 4: clipboard ----

            if msg.type == MessageType.CLIPBOARD_SUBMIT:
                # User explicitly approved — treat as chat with context prefix
                if not msg.text or not _brain:
                    continue
                clipboard_prompt = f"[Clipboard content]\n{msg.text}"
                await _stream_brain_response(ws, clipboard_prompt, cancel_event)
                continue

    except WebSocketDisconnect:
        logger.info("ws_disconnected", origin=origin)
        # Clean up any open audio buffers
        audio_buffers.clear()
    except Exception as e:
        logger.error("ws_error", error=str(e))
