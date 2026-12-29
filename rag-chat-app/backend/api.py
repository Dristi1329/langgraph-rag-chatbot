import sys
from pathlib import Path

# Locate the existing parent project directory
PROJECT_ROOT = Path(__file__).resolve().parents[2]

# Allow importing the existing LangGraph backend
sys.path.insert(0, str(PROJECT_ROOT))

# Load environment variables from the existing project
from dotenv import load_dotenv
load_dotenv(PROJECT_ROOT / ".env")

import json

import uuid

from fastapi import FastAPI, UploadFile, File, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

from langchain_core.messages import (
    AIMessage,
    AIMessageChunk,
    HumanMessage,
    ToolMessage,
)

from langgraph_rag_backend import (
    chatbot,
    ingest_pdf,
    retrieve_all_threads,
    thread_document_metadata,
)

app = FastAPI(title="LangGraph RAG Chatbot API")

# app.add_middleware(
#     CORSMiddleware,
#     allow_origins=["http://localhost:5173"],
#     allow_credentials=True,
#     allow_methods=["*"],
#     allow_headers=["*"],
# )


app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://localhost:3000",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


def extract_text(content):
    if isinstance(content, str):
        return content

    if isinstance(content, list):
        return "".join(
            block if isinstance(block, str)
            else block.get("text", "")
            for block in content
            if isinstance(block, str)
            or (
                isinstance(block, dict)
                and block.get("type") == "text"
            )
        )

    return ""


class ChatRequest(BaseModel):
    message: str


@app.get("/")
def home():
    return {"message": "LangGraph RAG API is running"}


@app.post("/api/chats")
def create_chat():
    return {"thread_id": str(uuid.uuid4())}


@app.delete("/api/chats/{thread_id}")
def delete_chat(thread_id: str):
    try:
        # Delete the thread checkpoints from LangGraph's checkpointer
        if hasattr(chatbot, "checkpointer") and chatbot.checkpointer:
            chatbot.checkpointer.delete_thread(thread_id)

        return {"message": "Chat deleted successfully", "thread_id": thread_id}

    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/api/chats")
def get_chats():
    return {"threads": retrieve_all_threads()}


@app.get("/api/chats/{thread_id}/messages")
def get_messages(thread_id: str):
    state = chatbot.get_state(
        config={"configurable": {"thread_id": thread_id}}
    )

    messages = []

    for msg in state.values.get("messages", []):
        if isinstance(msg, HumanMessage):
            messages.append({
                "role": "user",
                "content": extract_text(msg.content),
            })

        elif isinstance(msg, AIMessage) and not msg.tool_calls:
            content = extract_text(msg.content)

            if content:
                messages.append({
                    "role": "assistant",
                    "content": content,
                })

    return {
        "thread_id": thread_id,
        "messages": messages,
        "document": thread_document_metadata(thread_id),
    }


@app.post("/api/chats/{thread_id}/upload")
async def upload_pdf(thread_id: str, file: UploadFile = File(...)):
    if not file.filename.lower().endswith(".pdf"):
        raise HTTPException(400, "Only PDF files are allowed")

    try:
        summary = ingest_pdf(
            file_bytes=await file.read(),
            thread_id=thread_id,
            filename=file.filename,
        )

        return {
            "message": "PDF indexed successfully",
            "document": summary,
        }

    except Exception as e:
        raise HTTPException(500, str(e))


@app.post("/api/chats/{thread_id}/messages")
def send_message(thread_id: str, request: ChatRequest):

    def generate():
        config = {
            "configurable": {"thread_id": thread_id},
            "metadata": {"thread_id": thread_id},
        }

        try:
            for chunk, metadata in chatbot.stream(
                {"messages": [HumanMessage(content=request.message)]},
                config=config,
                stream_mode="messages",
            ):

                if isinstance(chunk, ToolMessage):
                    event = {
                        "type": "tool",
                        "name": chunk.name or "tool",
                    }

                elif isinstance(chunk, (AIMessage, AIMessageChunk)):
                    if getattr(chunk, "tool_calls", None):
                        continue

                    text = extract_text(chunk.content)

                    if not text:
                        continue

                    event = {
                        "type": "text",
                        "content": text,
                    }

                else:
                    continue

                yield f"data: {json.dumps(event)}\n\n"

            yield 'data: {"type": "done"}\n\n'

        except Exception as e:
            yield f"data: {json.dumps({'type': 'error', 'message': str(e)})}\n\n"

    return StreamingResponse(
        generate(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
        },
    )
