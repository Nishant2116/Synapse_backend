# neo4j_importer.py
import re
import pandas as pd
from typing import List, Optional, Tuple, Dict, Any
from neo4j import GraphDatabase, basic_auth, exceptions
from django.conf import settings

_LABEL_CLEAN_RE = re.compile(r"[^A-Za-z0-9_]")
_REL_CLEAN_RE = re.compile(r"[^A-Za-z0-9_]")

def sanitize_label(label: str) -> str:
    lab = str(label).strip()
    lab = re.sub(r"[\s\-]+", "_", lab)
    lab = _LABEL_CLEAN_RE.sub("", lab)
    if not lab:
        lab = "Node"
    if not re.match(r"^[A-Za-z_]", lab):
        lab = "_" + lab
    return lab

def sanitize_rel_type(rtype: str) -> str:
    t = str(rtype).strip()
    t = _REL_CLEAN_RE.sub("_", t).upper()
    return t if t else "RELATED_TO"

def split_labels(label_cell: Any, sep: str = "|") -> List[str]:
    if pd.isna(label_cell):
        return []
    return [sanitize_label(x.strip()) for x in str(label_cell).split(sep) if x.strip()]

def create_driver():
    """Uses config.py — no params needed."""
    return GraphDatabase.driver(settings.NEO4J_URI, auth=basic_auth(settings.NEO4J_USER, settings.NEO4J_PASSWORD))

def ensure_constraints(session, labels: List[str]):
    for lab in labels:
        try:
            session.run(f"CREATE CONSTRAINT IF NOT EXISTS FOR (n:{lab}) REQUIRE n.id IS UNIQUE")
        except:
            pass

def _rows(df: pd.DataFrame, id_col: str):
    all_rows = []
    for _, r in df.iterrows():
        props = {c: r[c] for c in df.columns if c != id_col and not pd.isna(r[c])}
        all_rows.append({"id": r[id_col], "props": props})
    return all_rows

def import_from_dfs(database: str,
                    nodes_df: pd.DataFrame,
                    rels_df: Optional[pd.DataFrame] = None,
                    batch_size: int = 300):
    """
    ZERO-CONFIG IMPORTER:
    - Auto-generate missing node IDs
    - Auto-detect label columns
    - Auto-detect src/tgt/type columns for relationships
    """

    if settings.NEO4J_PASSWORD is None:
        raise ValueError("NEO4J_PASSWORD is missing in .env")

    driver = create_driver()

    # --------------------------
    # Auto-detect node ID column
    # --------------------------
    id_col = next((c for c in nodes_df.columns if c.lower() in ("id", "node_id", "uid")), None)

    if id_col is None:
        id_col = "_auto_id"
        nodes_df[id_col] = [f"n{idx+1}" for idx in range(len(nodes_df))]

    # --------------------------
    # Auto-detect label column
    # --------------------------
    label_col = next((c for c in nodes_df.columns if c.lower() in ("label", "labels", "type")), None)
    if label_col is None:
        nodes_df["__label"] = "Node"
        label_col = "__label"

    # --------------------------
    # Auto-detect relationship columns
    # --------------------------
    src_col = tgt_col = type_col = None
    if rels_df is not None:
        cols = rels_df.columns

        src_col = next((c for c in cols if c.lower() in ("source_id","source","from","src")), None)
        tgt_col = next((c for c in cols if c.lower() in ("target_id","target","to","tgt")), None)
        type_col = next((c for c in cols if c.lower() in ("type","rel","relationship")), None)

        # fallback: first two columns are source/target
        if src_col is None and len(cols) >= 1:
            src_col = cols[0]
        if tgt_col is None and len(cols) >= 2:
            tgt_col = cols[1]
        if type_col is None:
            type_col = None  # default RELATED_TO

    try:
        with driver.session(database=database) as session:

            # -------------------
            # Create constraints
            # -------------------
            unique_labels = set()
            for lab in nodes_df[label_col].unique():
                unique_labels.update(split_labels(lab) or ["Node"])
            ensure_constraints(session, list(unique_labels))

            # -------------------
            # Import nodes
            # -------------------
            for raw_lab in nodes_df[label_col].unique():
                lab_list = split_labels(raw_lab) or ["Node"]
                cypher_labels = ":" + ":".join(lab_list)

                subset = nodes_df[nodes_df[label_col] == raw_lab]
                row_data = _rows(subset, id_col)

                for i in range(0, len(row_data), batch_size):
                    chunk = row_data[i:i+batch_size]
                    cypher = (
                        f"UNWIND $rows AS r "
                        f"MERGE (n{cypher_labels} {{id: r.id}}) "
                        f"SET n += r.props"
                    )
                    session.run(cypher, rows=chunk)

            # -------------------
            # Import relationships
            # -------------------
            if rels_df is not None and src_col and tgt_col:

                # build lookup: id, name, email
                lookup = {}
                for _, r in nodes_df.iterrows():
                    lookup[str(r[id_col])] = r[id_col]
                    if "name" in nodes_df.columns:
                        v = str(r.get("name"))
                        if v not in lookup:
                            lookup[v] = r[id_col]
                    if "email" in nodes_df.columns:
                        v = str(r.get("email"))
                        if v not in lookup:
                            lookup[v] = r[id_col]

                def resolve(v):
                    if pd.isna(v): return None
                    return lookup.get(str(v), str(v))  # fallback: use raw

                if type_col:
                    rel_types = rels_df[type_col].fillna("RELATED_TO").unique()
                else:
                    rel_types = ["RELATED_TO"]

                for rt in rel_types:
                    safe_rt = sanitize_rel_type(rt)
                    part = rels_df[rels_df[type_col] == rt] if type_col else rels_df

                    rows = []
                    for _, r in part.iterrows():
                        props = {c: r[c] for c in part.columns
                                 if c not in (src_col, tgt_col, type_col) and not pd.isna(r[c])}

                        rows.append({
                            "src": resolve(r[src_col]),
                            "tgt": resolve(r[tgt_col]),
                            "props": props
                        })

                    for i in range(0, len(rows), batch_size):
                        chunk = rows[i:i+batch_size]
                        cypher = (
                            "UNWIND $rows AS r "
                            "MATCH (a {id: r.src}), (b {id: r.tgt}) "
                            f"MERGE (a)-[rel:{safe_rt}]->(b) "
                            "SET rel += r.props"
                        )
                        session.run(cypher, rows=chunk)

            # -------------------
            # Summary
            # -------------------
            result = session.run("""
                MATCH (n)
                OPTIONAL MATCH (n)-[r]->(m)
                RETURN labels(n) AS labels, n.id AS id, n.name AS name,
                       collect({rel:type(r), to:m.id}) AS outgoing
                LIMIT 200
            """)

            return {"status": "success", "summary": [dict(row) for row in result]}

    finally:
        try:
            driver.close()
        except:
            pass
