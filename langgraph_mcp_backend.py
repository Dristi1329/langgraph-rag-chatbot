
from langgraph.graph import StateGraph, START, END
from typing import TypedDict, Annotated

from langchain_core.messages import BaseMessage, SystemMessage
from langchain_google_genai import ChatGoogleGenerativeAI

from langgraph.checkpoint.sqlite.aio import AsyncSqliteSaver
from langgraph.graph.message import add_messages
from langgraph.prebuilt import ToolNode, tools_condition

from langchain_core.tools import tool, BaseTool
from langchain_mcp_adapters.client import MultiServerMCPClient

from tavily import TavilyClient
from dotenv import load_dotenv

import aiosqlite
import requests
import asyncio
import threading
import os
import sys


# -------------------
# 0. Environment
# -------------------

load_dotenv()

BASE_DIR = os.path.dirname(os.path.abspath(__file__))


# -------------------
# 1. Async Event Loop
# -------------------

_ASYNC_LOOP = asyncio.new_event_loop()

_ASYNC_THREAD = threading.Thread(
    target=_ASYNC_LOOP.run_forever,
    daemon=True
)

_ASYNC_THREAD.start()


def _submit_async(coro):
    return asyncio.run_coroutine_threadsafe(
        coro, _ASYNC_LOOP
    )


def run_async(coro):
    return _submit_async(coro).result()


def submit_async_task(coro):
    """Schedule a coroutine on the backend event loop."""
    return _submit_async(coro)


# -------------------
# 2. LLM
# -------------------

llm = ChatGoogleGenerativeAI(
    model="gemini-3.5-flash-lite",
    temperature=0.7
)


SYSTEM_MESSAGE = SystemMessage(
    content="""
    You are a helpful and intelligent chatbot.

    You have access to multiple tools.

    TOOL USAGE RULES:

    1. CURRENT DATE AND TIME:
       Always use get_current_time for questions
       about current date, time, day or timezone.

    2. CALCULATIONS:
       Always use calculator for mathematical
       calculations.

    3. TEXT ANALYSIS:
       Always use text_analyzer for word count,
       character count and sentence count.

    4. WEB SEARCH:
       Use web_search (Tavily) for latest news,
       external information, research and
       internet searches.

    5. STOCK PRICES:
       Use get_stock_price when the user asks
       for stock prices or market quotes.

    6. CHATBOT HELP:
       Use chatbot_help when the user asks
       about your capabilities.

    7. Never use web search for simple
       calculations or current time questions.

    8. If a tool fails, explain the error clearly.
       Do not pretend that the operation succeeded.

    Answer users in a clear and friendly manner.
    """
)


# -------------------
# 3. Tavily Web Search
# -------------------

tavily_api_key = os.getenv("TAVILY_API_KEY")

if not tavily_api_key:
    raise ValueError("TAVILY_API_KEY missing from .env")

tavily_client = TavilyClient(
    api_key=tavily_api_key
)


@tool
def web_search(query: str) -> str:
    """
    Search the internet for latest information,
    news, research and external information using Tavily.
    """

    try:
        response = tavily_client.search(
            query=query,
            search_depth="basic",
            max_results=5
        )

        results = response.get("results", [])

        if not results:
            return "No search results found."

        formatted_results = []

        for result in results:
            formatted_results.append(
                f"""
                Title: {result.get('title', '')}
                URL: {result.get('url', '')}
                Content: {result.get('content', '')}
                """
            )

        return "\n".join(formatted_results)

    except Exception as e:
        return f"Tavily search unavailable: {str(e)}"


# -------------------
# 4. Stock Price Tool
# -------------------

@tool
def get_stock_price(symbol: str) -> dict:
    """
    Fetch stock price information using Alpha Vantage.
    Example symbols: AAPL, TSLA, MSFT.
    """

    try:
        api_key = os.getenv("ALPHA_VANTAGE_API_KEY")

        if not api_key:
            return {"error": "Alpha Vantage API key missing."}

        url = "https://www.alphavantage.co/query"

        params = {
            "function": "GLOBAL_QUOTE",
            "symbol": symbol,
            "apikey": api_key
        }

        response = requests.get(
            url,
            params=params,
            timeout=15
        )

        response.raise_for_status()

        return response.json()

    except Exception as e:
        return {"error": str(e)}


# -------------------
# 5. MCP Client
# -------------------

client = MultiServerMCPClient(
    {
        "dristi_chatbot": {
            "transport": "stdio",  #it means local server which we are using with name mcp_server.py
            "command": sys.executable,
            "args": [
                os.path.join(BASE_DIR, "mcp_server.py")
            ],
        }
    }
)


# -------------------
# 6. Load MCP Tools
# -------------------

def load_mcp_tools() -> list[BaseTool]:

    try:

        loaded_tools = run_async(
            client.get_tools()
        )

        print("\n========== MCP TOOLS ==========")

        for t in loaded_tools:
            print(f"Loaded: {t.name}")

        print("===============================\n")

        return loaded_tools

    except Exception as e:

        print("MCP LOADING ERROR:", repr(e))

        return []


mcp_tools = load_mcp_tools()


# -------------------
# 7. Bind All Tools
# -------------------

tools = [
    web_search,
    get_stock_price,
    *mcp_tools
]

print("\n========== ALL TOOLS ==========")

for t in tools:
    print(t.name)

print("================================\n")


llm_with_tools = llm.bind_tools(tools)

tool_node = ToolNode(tools)


# -------------------
# 8. State
# -------------------

class ChatState(TypedDict):
    messages: Annotated[
        list[BaseMessage],
        add_messages
    ]


# -------------------
# 9. Chat Node
# -------------------

async def chat_node(state: ChatState):

    messages = [
        SYSTEM_MESSAGE,
        *state["messages"]
    ]

    response = await llm_with_tools.ainvoke(
        messages
    )

    return {
        "messages": [response]
    }


# -------------------
# 10. Checkpointer
# -------------------

async def _init_checkpointer():

    conn = await aiosqlite.connect(
        database=os.path.join(BASE_DIR, "chatbot.db")
    )

    return AsyncSqliteSaver(conn)


checkpointer = run_async(
    _init_checkpointer()
)


# -------------------
# 11. LangGraph
# -------------------

graph = StateGraph(ChatState)

graph.add_node(
    "chat_node",
    chat_node
)

graph.add_node(
    "tools",
    tool_node
)

graph.add_edge(
    START,
    "chat_node"
)

graph.add_conditional_edges(
    "chat_node",
    tools_condition
)

graph.add_edge(
    "tools",
    "chat_node"
)


chatbot = graph.compile(
    checkpointer=checkpointer
)


# -------------------
# 12. Thread Management
# -------------------

async def _alist_threads():

    all_threads = set()

    async for checkpoint in checkpointer.alist(None):

        all_threads.add(
            checkpoint.config["configurable"]["thread_id"]
        )

    return list(all_threads)


def retrieve_all_threads():

    return run_async(
        _alist_threads()
    )
