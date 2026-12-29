
import queue
import uuid

import streamlit as st

from langgraph_mcp_backend import (
    chatbot,
    retrieve_all_threads,
    submit_async_task
)

from langchain_core.messages import (
    AIMessage,
    AIMessageChunk,
    HumanMessage,
    ToolMessage
)


# ============================================================
# 1. Utilities
# ============================================================

def generate_thread_id():
    return str(uuid.uuid4())


def extract_text(content):
    """
    Extract readable text from Gemini's response content.
    Handles strings, lists of content blocks and dictionaries.
    """

    if isinstance(content, str):
        return content

    if isinstance(content, dict):

        if content.get("type") == "text":
            return content.get("text", "")

        return ""

    if isinstance(content, list):

        text_parts = []

        for block in content:

            if isinstance(block, str):
                text_parts.append(block)

            elif isinstance(block, dict):

                if block.get("type") == "text":
                    text_parts.append(block.get("text", ""))

        return "".join(text_parts)

    return ""


def add_thread(thread_id):

    if thread_id not in st.session_state["chat_threads"]:
        st.session_state["chat_threads"].append(thread_id)


def reset_chat():

    thread_id = generate_thread_id()

    st.session_state["thread_id"] = thread_id
    st.session_state["message_history"] = []

    add_thread(thread_id)


def load_conversation(thread_id):

    config = {
        "configurable": {
            "thread_id": thread_id
        }
    }

    state = chatbot.get_state(config=config)

    return state.values.get("messages", [])


# ============================================================
# 2. Session Initialization
# ============================================================

if "message_history" not in st.session_state:
    st.session_state["message_history"] = []

if "thread_id" not in st.session_state:
    st.session_state["thread_id"] = generate_thread_id()

if "chat_threads" not in st.session_state:
    st.session_state["chat_threads"] = retrieve_all_threads()

add_thread(st.session_state["thread_id"])


# ============================================================
# 3. Sidebar
# ============================================================

st.sidebar.title("Chatbot")

if st.sidebar.button("New Chat", use_container_width=True):

    reset_chat()
    st.rerun()


st.sidebar.header("My Conversations")

for thread_id in st.session_state["chat_threads"][::-1]:

    if st.sidebar.button(
        str(thread_id),
        key=f"thread_{thread_id}",
        use_container_width=True
    ):

        st.session_state["thread_id"] = thread_id

        messages = load_conversation(thread_id)

        temp_messages = []

        for msg in messages:

            # User messages
            if isinstance(msg, HumanMessage):

                content = extract_text(msg.content)

                if content:
                    temp_messages.append({
                        "role": "user",
                        "content": content
                    })

            # Assistant messages
            elif isinstance(msg, AIMessage):

                # Ignore tool-call-only messages
                if msg.tool_calls:
                    continue

                content = extract_text(msg.content)

                if content:
                    temp_messages.append({
                        "role": "assistant",
                        "content": content
                    })

            # ToolMessage is intentionally not displayed
            elif isinstance(msg, ToolMessage):
                continue

        st.session_state["message_history"] = temp_messages

        st.rerun()


# ============================================================
# 4. Main Chat UI
# ============================================================

st.title("Chatbot")


# Display previous messages

for message in st.session_state["message_history"]:

    with st.chat_message(message["role"]):
        st.markdown(message["content"])


# Chat input

user_input = st.chat_input("Type here...")


# ============================================================
# 5. Process User Input
# ============================================================

if user_input:

    # Save and display user message

    st.session_state["message_history"].append({
        "role": "user",
        "content": user_input
    })

    with st.chat_message("user"):
        st.markdown(user_input)


    # LangGraph configuration

    CONFIG = {
        "configurable": {
            "thread_id": st.session_state["thread_id"]
        },
        "metadata": {
            "thread_id": st.session_state["thread_id"]
        },
        "run_name": "chat_turn"
    }


    # ========================================================
    # 6. Assistant Streaming
    # ========================================================

    with st.chat_message("assistant"):

        status_holder = {
            "box": None
        }


        def ai_only_stream():

            event_queue = queue.Queue()


            async def run_stream():

                try:

                    async for message_chunk, metadata in chatbot.astream(
                        {
                            "messages": [
                                HumanMessage(content=user_input)
                            ]
                        },
                        config=CONFIG,
                        stream_mode="messages"
                    ):

                        event_queue.put(
                            ("message", message_chunk, metadata)
                        )


                except Exception as exc:

                    event_queue.put(
                        ("error", exc, None)
                    )


                finally:

                    event_queue.put(
                        ("done", None, None)
                    )


            # Run async LangGraph execution
            submit_async_task(run_stream())


            # Consume streamed events

            while True:

                event_type, message_chunk, metadata = event_queue.get()


                if event_type == "done":
                    break


                if event_type == "error":
                    raise message_chunk


                # ------------------------------------------------
                # Tool execution status
                # ------------------------------------------------

                if isinstance(message_chunk, ToolMessage):

                    tool_name = getattr(
                        message_chunk,
                        "name",
                        "tool"
                    )

                    if status_holder["box"] is None:

                        status_holder["box"] = st.status(
                            f"🔧 Using `{tool_name}`...",
                            expanded=True
                        )

                    else:

                        status_holder["box"].update(
                            label=f"🔧 Using `{tool_name}`...",
                            state="running",
                            expanded=True
                        )


                # ------------------------------------------------
                # Assistant response streaming
                # ------------------------------------------------

                if isinstance(
                    message_chunk,
                    (AIMessage, AIMessageChunk)
                ):

                    content = extract_text(
                        message_chunk.content
                    )

                    if content:
                        yield content


        # ====================================================
        # 7. Display Final Assistant Response
        # ====================================================

        try:

            ai_message = st.write_stream(
                ai_only_stream()
            )

        except Exception as e:

            ai_message = f"Sorry, an error occurred: {str(e)}"

            st.error(ai_message)


        # Finalize tool status

        if status_holder["box"] is not None:

            status_holder["box"].update(
                label="✅ Tool execution finished",
                state="complete",
                expanded=False
            )


    # ========================================================
    # 8. Save Assistant Response
    # ========================================================

    st.session_state["message_history"].append({
        "role": "assistant",
        "content": ai_message
    })
