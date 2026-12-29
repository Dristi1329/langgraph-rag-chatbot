from langgraph.graph import StateGraph,START,END
from typing import TypedDict,Annotated
from langchain_core.messages import BaseMessage
from langchain_google_genai import ChatGoogleGenerativeAI
from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.graph.message import add_messages
from langgraph.graph.message import add_messages
from dotenv import load_dotenv
import sqlite3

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

#this below 2 lines of code is going to create db with name chatbot if not created and then checkpointer will going to save values inside chatbot database
conn=sqlite3.connect(database='chatbot.db',check_same_thread=False) #Sqlite3 only works on single thread ,so that's why we are using false ,beacsue in future we are going to sue multiple thread
checkpointer=SqliteSaver(conn=conn) #Checkpointer


graph=StateGraph(ChatState)

# add node
graph.add_node('chat_node',chat_node)

#add edges
graph.add_edge(START,'chat_node')
graph.add_edge('chat_node',END)

chatbot=graph.compile(checkpointer=checkpointer)


# to add db thread:
def retrieve_all_threads():
    all_threads = set()
    for checkpoint in checkpointer.list(None):
        all_threads.add(checkpoint.config['configurable']['thread_id'])

    return list(all_threads)
