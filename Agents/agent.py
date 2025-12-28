"""
LangGraph ReAct Agent for Knowledge Graph Queries
Uses tools to interact with Neo4j and respond to user questions
"""

import os
from typing import Annotated, TypedDict
from langchain_groq import ChatGroq
from langchain_core.messages import HumanMessage, AIMessage, SystemMessage
from langchain_core.tools import tool
from langgraph.graph.message import add_messages
from langgraph.prebuilt import create_react_agent
from chat.services import get_neo4j_driver
from .wrapper import GroqToolWrapper

@tool
def query_knowledge_graph(cypher_query: str) -> str:
    """
    Execute a Cypher query on the Neo4j knowledge graph.
    
    Args:
        cypher_query: A valid Cypher query string
        
    Returns:
        Query results as a formatted string
    """
    from django.conf import settings
    
    print(f"DEBUG: Executing Cypher: {cypher_query}")
    driver = get_neo4j_driver()
    results = []
    
    try:
        with driver.session(database=settings.NEO4J_DB) as session:
            res = session.run(cypher_query)
            results = [dict(record) for record in res]
        print(f"DEBUG: Cypher Results: {results}")
    except Exception as e:
        error_msg = f"Error executing query: {str(e)}"
        print(f"DEBUG: {error_msg}")
        return error_msg
    finally:
        driver.close()
    
    if not results:
        return "No results found."
    
    return str(results)

@tool
def get_graph_schema() -> str:
    """
    Get the schema of the knowledge graph including node labels, relationship types, and sample data.
    
    Returns:
        Detailed graph schema information with examples
    """
    from django.conf import settings
    
    print("DEBUG: Getting graph schema...")
    driver = get_neo4j_driver()
    
    try:
        with driver.session(database=settings.NEO4J_DB) as session:
            # Get node labels
            labels = session.run("CALL db.labels()").value()
            
            # Get relationship types
            types = session.run("CALL db.relationshipTypes()").value()
            
            # Get sample nodes for each label with their properties
            schema_parts = [f"Node Labels: {labels}", f"Relationship Types: {types}", "\nSample Data:"]
            
            for label in labels[:10]:  # Limit to first 10 labels
                sample_query = f"""
                MATCH (n:{label})
                RETURN n LIMIT 3
                """
                samples = session.run(sample_query)
                schema_parts.append(f"\n{label} nodes:")
                
                for record in samples:
                    node = record['n']
                    props = dict(node)
                    # Show key properties
                    key_props = {k: v for k, v in props.items() if k in ['id', 'name', 'label', 'summary', 'type']}
                    if not key_props:
                        key_props = {k: v for k, v in list(props.items())[:3]}  # First 3 properties
                    schema_parts.append(f"  - {key_props}")
            
            schema = "\n".join(schema_parts)
        print(f"DEBUG: Schema retrieved: {schema}")
    except Exception as e:
        error_msg = f"Error getting schema: {str(e)}"
        print(f"DEBUG: {error_msg}")
        return error_msg
    finally:
        driver.close()
    
    return schema

# Create tools list
tools = [query_knowledge_graph, get_graph_schema]

# Initialize Groq LLM
llm = ChatGroq(
    model="llama-3.3-70b-versatile",
    temperature=0,
    api_key=os.getenv("GROQ_API_KEY")
)

# Create the wrapped model
wrapped_model = GroqToolWrapper(llm, tools)

# Create the agent using the prebuilt function
graph = create_react_agent(wrapped_model, tools)

def run_agent(question: str, chat_history: list = None, file_id: str = None) -> tuple[str, str]:
    """
    Run the ReAct agent with a question
    Optionally filter by file_id
    
    Args:
        question: User's question
        chat_history: Optional list of previous messages
        file_id: Optional file ID to filter queries
        
    Returns:
        Tuple of (answer, cypher_query_if_any)
    """
    # Build messages list
    messages = chat_history or []
    messages.append(HumanMessage(content=question))
    
    # Run the agent with recursion limit and file context
    # create_react_agent returns a CompiledGraph that expects 'messages' key
    result = graph.invoke(
        {"messages": messages},
        config={
            "recursion_limit": 15,  # Limit to prevent infinite loops
            "configurable": {"file_id": file_id}  # Pass file_id through config
        }
    )
    
    # Extract answer
    final_message = result["messages"][-1]
    answer = final_message.content if hasattr(final_message, "content") else str(final_message)
    
    # Extract Cypher query if any tool was called
    cypher_query = None
    for msg in result["messages"]:
        if hasattr(msg, "tool_calls") and msg.tool_calls:
            for tool_call in msg.tool_calls:
                if tool_call["name"] == "query_knowledge_graph":
                    cypher_query = tool_call["args"].get("cypher_query")
                    break
    
    return answer, cypher_query
