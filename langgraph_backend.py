from langgraph.graph import StateGraph,START,END
from typing import TypedDict,Annotated
from langchain_core.messages import BaseMessage
from langchain_google_genai import ChatGoogleGenerativeAI
from langgraph.checkpoint.memory import MemorySaver
from langgraph.graph.message import add_messages


from langgraph.graph.message import add_messages
from dotenv import load_dotenv

load_dotenv()

llm=ChatGoogleGenerativeAI(
    model="gemini-3.5-flash-lite", 
    temperature=0.7
)

class ChatState(TypedDict):

    messages:Annotated[list[BaseMessage],add_messages]


def chat_node(state: ChatState):

    # Take user query from state
    messages = state["messages"]


    print("MESSAGES:", messages)
    print("LAST MESSAGE:", messages[-1] if messages else "EMPTY")

    # Send to LLM
    response = llm.invoke(messages)

    # Store response in state
    return {'messages': [response]}


#Checkpointer

checkpointer=MemorySaver()

graph=StateGraph(ChatState)

# add node
graph.add_node('chat_node',chat_node)

#add edges
graph.add_edge(START,'chat_node')
graph.add_edge('chat_node',END)

chatbot=graph.compile(checkpointer=checkpointer)
