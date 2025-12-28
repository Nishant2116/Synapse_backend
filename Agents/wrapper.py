
import os
import json
import re


from langchain_core.runnables import Runnable
from langchain_core.messages import SystemMessage, AIMessage, HumanMessage

def parse_tool_call(response, tool_map):
    """
    Manually parse JSON tool calls from LLM response content.
    Bypasses strict API validation by handling the parsing locally.
    """
    content = response.content
    tool_calls = []
    
    # Look for JSON block
    json_match = re.search(r'\{.*\}', content, re.DOTALL)
    if json_match:
        try:
            data = json.loads(json_match.group(0))
            if "tool" in data and "args" in data:
                tool_name = data["tool"]
                tool_args = data["args"]
                
                if tool_name in tool_map:
                    # Manually construct the tool call
                    tool_calls.append({
                        "name": tool_name,
                        "args": tool_args,
                        "id": f"call_{os.urandom(4).hex()}"
                    })
        except:
            pass # Not valid JSON or not a tool call
            
    # Return a new AIMessage with the tool calls
    return AIMessage(content=content, tool_calls=tool_calls)

class GroqToolWrapper(Runnable):
    """
    Wrapper for Groq LLM to handle manual tool calling.
    Intercepts bind_tools to do nothing (avoiding API error)
    and intercepts invoke to inject prompts and parse output.
    """
    def __init__(self, model, tools):
        self.model = model
        self.tools = tools
        self.tool_map = {t.name: t for t in tools}
        
    def bind_tools(self, tools, **kwargs):
        # Return self to trick create_react_agent into thinking tools are bound
        # We don't actually bind them to the API to avoid validation errors
        return self
        
    def invoke(self, input, config=None, **kwargs):
        # 'input' is usually a list of messages
        messages = input if isinstance(input, list) else input.get("messages", [])
        
        # Convert ToolMessages to HumanMessages so the model sees them even without bind_tools
        # and ensure AIMessages with tool_calls are treated as text
        converted_messages = []
        for m in messages:
            if m.type == "tool":
                # Convert ToolMessage to HumanMessage
                converted_messages.append(HumanMessage(content=f"Tool Result: {m.content}"))
            elif m.type == "ai" and hasattr(m, "tool_calls") and m.tool_calls:
                # Keep the original content (JSON) but maybe strip tool_calls to avoid confusion
                # if the model doesn't support them natively in this mode.
                # However, we need to keep the content so the model knows what it asked.
                converted_messages.append(AIMessage(content=m.content))
            else:
                converted_messages.append(m)
        
        messages = converted_messages
        
        # Inject system prompt with tool definitions if not present
        if not any(isinstance(m, SystemMessage) for m in messages):
            system_msg = SystemMessage(content="""You are Synapse AI, a helpful Knowledge Graph assistant.

You have access to the following tools:

1. query_knowledge_graph: Execute a Cypher query on the Neo4j knowledge graph.
   - Arguments: {"cypher_query": "string"}
   
2. get_graph_schema: Get the schema of the knowledge graph (node labels and relationship types).
   - Arguments: {}

To use a tool, you MUST respond with a JSON object in the following format ONLY:
{
    "tool": "tool_name",
    "args": { ... arguments ... }
}

Example:
{
    "tool": "query_knowledge_graph",
    "args": {"cypher_query": "MATCH (n:Person) RETURN n LIMIT 5"}
}

CRITICAL INSTRUCTIONS:
1. For ANY question about data (what's in X, show me Y, etc.), you MUST use tools - NEVER make up answers
2. ALWAYS call get_graph_schema FIRST to see what node labels and relationships exist
3. Then construct a Cypher query based on the ACTUAL schema
4. Use CONTAINS for partial text matching: WHERE toLower(n.name) CONTAINS 'keyword'
5. For "what does X include" questions, use: MATCH (doc)-[r]-(item) WHERE doc.name CONTAINS 'X' RETURN doc, type(r), item
6. After getting tool results, provide a clear summary in natural language
7. For greetings (hi, hello), respond warmly WITHOUT using tools

WORKFLOW:
User asks about data → Call get_graph_schema() → Construct query with actual labels → Call query_knowledge_graph() → Summarize results

DO NOT explain what you would do - ACTUALLY DO IT by calling the tools!
""")
            messages = [system_msg] + messages
            
        # Invoke the real model
        response = self.model.invoke(messages, config=config, **kwargs)
        print(f"DEBUG: Raw LLM Response: {response.content}")
        
        # Parse tool calls
        response = parse_tool_call(response, self.tool_map)
        print(f"DEBUG: Parsed Tool Calls: {getattr(response, 'tool_calls', 'None')}")
        print(f"DEBUG: Response Type: {type(response)}")
        
        return response
