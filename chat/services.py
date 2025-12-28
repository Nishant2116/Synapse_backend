import os
import uuid
import logging
import traceback
from io import StringIO

import pandas as pd
from groq import Groq
from django.conf import settings
from neo4j import GraphDatabase

from .models import ChatMessage, UploadedFile
from .utils.neo4j_importer import import_from_dfs
from .utils.prompt import prompt as GRAPH_PROMPT
from .utils.pdf_utils import extract_text_from_pdf

logger = logging.getLogger(__name__)

# Configure Groq
groq_client = Groq(api_key=os.getenv("GROQ_API_KEY"))

def get_neo4j_driver():
    """Create and return a Neo4j driver instance."""
    return GraphDatabase.driver(
        settings.NEO4J_URI, 
        auth=(settings.NEO4J_USER, settings.NEO4J_PASSWORD)
    )

def process_file_upload(file_obj):
    """
    Process uploaded file (PDF or Text), generate graph, and import to Neo4j.
    Returns file_id and processing stats.
    """
    filename = file_obj.name
    file_id = str(uuid.uuid4())
    
    uploaded_file = UploadedFile.objects.create(
        filename=filename,
        file_id=file_id,
        processing_status='processing'
    )
    
    try:
        content = file_obj.read()
        text = ""
        
        if filename.lower().endswith('.pdf'):
            temp_path = f"/tmp/{filename}"
            # Ensure safe write
            with open(temp_path, "wb") as f:
                f.write(content)
            try:
                text = extract_text_from_pdf(temp_path)
            finally:
                if os.path.exists(temp_path):
                    os.remove(temp_path)
        else:
            text = content.decode('utf-8', errors='ignore')
            
        if not text:
            raise ValueError("No text extracted from file")
            
        # Generate Graph Data
        nodes_df, rels_df = generate_graph_from_text(text)
        
        # Add metadata
        nodes_df['file_id'] = file_id
        rels_df['file_id'] = file_id
        
        # Import to Neo4j
        import_from_dfs(
            database=settings.NEO4J_DB,
            nodes_df=nodes_df,
            rels_df=rels_df
        )
        
        # Update record
        uploaded_file.node_count = len(nodes_df)
        uploaded_file.edge_count = len(rels_df)
        uploaded_file.processing_status = 'completed'
        uploaded_file.save()
        
        return {
            'file_id': file_id,
            'filename': filename,
            'node_count': len(nodes_df),
            'edge_count': len(rels_df),
            'status': 'completed'
        }
        
    except Exception as e:
        logger.error(f"Error processing file upload: {e}")
        # Log specifics if needed, but keep code clean
        uploaded_file.processing_status = 'failed'
        uploaded_file.save()
        raise e

def generate_graph_from_text(text):
    """
    Uses LLM to extract nodes and relationships from text.
    Returns (nodes_df, rels_df).
    """
    if not os.getenv("GROQ_API_KEY"):
        raise EnvironmentError("GROQ_API_KEY not configured")

    # Limit context if too large
    truncated_text = text[:50000] 
    
    response = groq_client.chat.completions.create(
        model="llama-3.3-70b-versatile",
        messages=[
            {"role": "system", "content": GRAPH_PROMPT},
            {"role": "user", "content": f"RAW_TEXT:\n{truncated_text}"}
        ],
        temperature=0
    )
    
    content = response.choices[0].message.content
    
    # Parse the marked blocks
    nodes_csv = ""
    rels_csv = ""
    
    current_block = None
    for line in content.split('\n'):
        if "---nodes.csv---" in line:
            current_block = "nodes"
            continue
        elif "---relationships.csv---" in line:
            current_block = "rels"
            continue
            
        if current_block == "nodes":
            nodes_csv += line + "\n"
        elif current_block == "rels":
            rels_csv += line + "\n"
    
    # Convert to DataFrames
    try:
        if nodes_csv.strip():
            try:
                nodes_df = pd.read_csv(StringIO(nodes_csv), on_bad_lines='skip')
            except TypeError:
                nodes_df = pd.read_csv(StringIO(nodes_csv), error_bad_lines=False, warn_bad_lines=True)
        else:
            nodes_df = pd.DataFrame()

        if rels_csv.strip():
            try:
                rels_df = pd.read_csv(StringIO(rels_csv), on_bad_lines='skip')
            except TypeError:
                rels_df = pd.read_csv(StringIO(rels_csv), error_bad_lines=False, warn_bad_lines=True)
        else:
            rels_df = pd.DataFrame()
            
    except Exception:
        logger.error("Error parsing generated CSV data")
        nodes_df = pd.DataFrame()
        rels_df = pd.DataFrame()
    
    return nodes_df, rels_df

def generate_cypher(question, schema):
    """
    Translate natural language question to Cypher query using provided schema.
    """
    system_prompt = f"""
    You are an expert Neo4j Cypher translator.
    Schema:
    {schema}
    
    Task: Convert the user's question into a Cypher query ONLY if it's asking about data in the graph.
    
    Rules:
    1. If the question is a greeting (hi, hello, hey) or casual conversation, return: NO_QUERY_NEEDED
    2. If asking about the graph data, return ONLY the Cypher query (no markdown, no explanation)
    3. Use case-insensitive matching for string properties (e.g. toLower(n.name) CONTAINS toLower('value'))
    4. Limit results to 10 unless specified
    5. For questions like "what's in the graph" or "show me data", use: MATCH (n) RETURN n LIMIT 10
    """
    
    response = groq_client.chat.completions.create(
        model="llama-3.3-70b-versatile",
        messages=[
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": question}
        ],
        temperature=0
    )
    return response.choices[0].message.content.strip()

def get_schema():
    """Retrieve current database schema (labels and relationship types)."""
    driver = get_neo4j_driver()
    try:
        with driver.session() as session:
            labels = session.run("CALL db.labels()").value()
            types = session.run("CALL db.relationshipTypes()").value()
            return f"Node Labels: {labels}\nRelationship Types: {types}"
    finally:
        driver.close()

def answer_question(question: str, session_id: str = None, file_id: str = None):
    """
    Answer a user question using the ReAct agent, optionally filtered by file_id.
    """
    from Agents.agent import run_agent
    
    # Retrieve limited chat history context
    chat_history = []
    if session_id:
        messages = ChatMessage.objects.filter(session_id=session_id).order_by('timestamp')[:10]
        for msg in messages:
            role = "human" if msg.sender == "user" else "assistant"
            chat_history.append({"role": role, "content": msg.content})
    
    # Execute agent
    answer, cypher = run_agent(question, chat_history, file_id=file_id)
    
    # Persist interaction
    if session_id:
        ChatMessage.objects.create(
            session_id=session_id,
            sender="user",
            content=question
        )
        ChatMessage.objects.create(
            session_id=session_id,
            sender="assistant",
            content=answer,
            cypher_query=cypher
        )
    
    return answer, cypher

def get_graph_stats():
    """Return basic counts of nodes and relationships."""
    driver = get_neo4j_driver()
    try:
        with driver.session(database=settings.NEO4J_DB) as session:
            node_count = session.run("MATCH (n) RETURN count(n) as count").single()['count']
            rel_count = session.run("MATCH ()-[r]->() RETURN count(r) as count").single()['count']
            return {'total_nodes': node_count, 'total_relationships': rel_count}
    finally:
        driver.close()

def get_graph_data(file_id=None):
    """
    Fetch nodes and relationships for visualization.
    """
    driver = get_neo4j_driver()
    graph_data = {'nodes': [], 'edges': []}
    
    try:
        with driver.session(database=settings.NEO4J_DB) as session:
            # Construct queries based on filter
            if file_id:
                nodes_query = """
                    MATCH (n)
                    WHERE n.file_id = $file_id
                    RETURN id(n) as id, labels(n) as labels, properties(n) as properties
                    LIMIT 100
                """
                
                # Fetch related edges where both nodes are in the subset
                rels_query = """
                    MATCH (a)-[r]->(b)
                    WHERE r.file_id = $file_id 
                    AND id(a) IN $node_ids 
                    AND id(b) IN $node_ids
                    RETURN id(a) as source, id(b) as target, type(r) as type, properties(r) as properties
                    LIMIT 200
                """
                params = {'file_id': file_id}
            else:
                nodes_query = """
                    MATCH (n)
                    RETURN id(n) as id, labels(n) as labels, properties(n) as properties
                    LIMIT 100
                """
                rels_query = """
                    MATCH (a)-[r]->(b)
                    WHERE id(a) IN $node_ids AND id(b) IN $node_ids
                    RETURN id(a) as source, id(b) as target, type(r) as type, properties(r) as properties
                    LIMIT 200
                """
                params = {}

            # Execute Node Query
            nodes_result = session.run(nodes_query, **params)
            node_ids = set()
            
            for record in nodes_result:
                node_id = record['id']
                node_ids.add(node_id)
                props = record['properties']
                labels = record['labels']
                
                graph_data['nodes'].append({
                    'id': str(node_id),
                    'label': props.get('name', props.get('id', f"Node {node_id}")),
                    'type': labels[0] if labels else 'Unknown',
                    'properties': props
                })
            
            # Execute Relationship Query
            rels_result = session.run(rels_query, node_ids=list(node_ids), **params)
            
            for record in rels_result:
                graph_data['edges'].append({
                    'source': str(record['source']),
                    'target': str(record['target']),
                    'type': record['type'],
                    'properties': record['properties']
                })
                
    finally:
        driver.close()
    
    return graph_data
