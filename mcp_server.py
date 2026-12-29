
from fastmcp import FastMCP
from datetime import datetime
from zoneinfo import ZoneInfo
import ast
import operator
import re

# Initialize MCP server
mcp = FastMCP("Dristi-Chatbot-Tools")


# 1. Current date and time
@mcp.tool()
def get_current_time() -> dict:
    """
    Get the current date and time in India (IST).

    ALWAYS use this tool when the user asks:
    - What is the current time?
    - What is today's date?
    - What time is it in India?
    - What is the current date and day?

    Do not use web search for current date or time.
    """
    now = datetime.now(ZoneInfo("Asia/Kolkata"))

    return {
        "date": now.strftime("%d-%m-%Y"),
        "time": now.strftime("%I:%M:%S %p"),
        "timezone": "Asia/Kolkata"
    }


# 2. Calculator
@mcp.tool()
def calculator(expression: str) -> dict:
    """
    Evaluate basic mathematical expressions.
    Supports addition, subtraction, multiplication,
    division, modulo and exponentiation.
    Example: (10 + 5) * 2
    """

    operators = {
        ast.Add: operator.add,
        ast.Sub: operator.sub,
        ast.Mult: operator.mul,
        ast.Div: operator.truediv,
        ast.Mod: operator.mod,
        ast.Pow: operator.pow,
        ast.USub: operator.neg,
        ast.UAdd: operator.pos
    }

    def evaluate(node):
        if isinstance(node, ast.Constant) and type(node.value) in (int, float):
            return node.value

        if isinstance(node, ast.BinOp) and type(node.op) in operators:
            left = evaluate(node.left)
            right = evaluate(node.right)

            if isinstance(node.op, ast.Pow) and abs(right) > 1000:
                raise ValueError("Exponent is too large")

            result = operators[type(node.op)](left, right)

            if abs(result) > 1e100:
                raise ValueError("Result is too large")

            return result

        if isinstance(node, ast.UnaryOp) and type(node.op) in operators:
            return operators[type(node.op)](evaluate(node.operand))

        raise ValueError("Unsupported mathematical expression")

    try:
        tree = ast.parse(expression, mode="eval")
        result = evaluate(tree.body)

        return {
            "expression": expression,
            "result": result
        }

    except Exception as e:
        return {"error": str(e)}


# 3. Text analyzer
@mcp.tool()
def text_analyzer(text: str) -> dict:
    """
    Analyze text and return word count,
    character count and sentence count.
    """

    words = text.split()
    sentences = len(re.findall(r'[.!?]+', text))

    return {
        "word_count": len(words),
        "character_count": len(text),
        "characters_without_spaces": len(
            text.replace(" ", "")
        ),
        "sentence_count": sentences
    }


# 4. Chatbot help
@mcp.tool()
def chatbot_help() -> dict:
    """Get information about the chatbot's available capabilities."""

    return {
        "name": "Dristi's Chatbot",
        "capabilities": [
            "General conversation",
            "Web search",
            "Stock price lookup",
            "Mathematical calculations",
            "Current date and time",
            "Text analysis"
        ]
    }


if __name__ == "__main__":
    mcp.run(transport="stdio")




# -------------------
# 6. Load MCP Tools
# -------------------

def load_mcp_tools() -> list[BaseTool]:

    try:

        loaded_tools = run_async(client.get_tools())

        print("\n========== MCP TOOLS LOADED ==========")

        for t in loaded_tools:
            print("Tool name:", t.name)
            print("Description:", t.description)
            print("-------------------------------------")

        print("======================================\n")

        return loaded_tools

    except Exception as e:

        print("MCP LOADING ERROR:", repr(e))

        return []


mcp_tools = load_mcp_tools()

