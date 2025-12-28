prompt="""
You are an expert information extractor that converts unstructured PDF text into graph-ready data.

INPUT:
- RAW_TEXT: the full raw text extracted from a PDF (may include OCR artifacts).
- DOC_ID (optional): a short identifier for the PDF (filename, UUID, or URL).

GOAL:
Produce exactly two CSV blocks (no commentary, no extra JSON, no markdown):
1) nodes.csv
2) relationships.csv

Each block must begin with the header line:
---nodes.csv---
(or)
---relationships.csv---

GENERAL RULES (must follow exactly)
1. Nodes CSV:
   - Required columns (must appear in header): id,label
   - You MAY add any additional columns that make sense from the text (name, role, page, summary, confidence, created_on, metric, value, etc.).
   - Each node row must have a stable unique id (short, human-friendly, e.g., p1, n1, pr1). If you can't extract a name use a generated id but still include a short "summary" or "excerpt" property that justifies the node.
   - For provenance, include a `page` column when possible and a `source_excerpt` column with the sentence or phrase that supports the node.
   - Add a `confidence` column (0.0–1.0) when appropriate; if certain, use >0.85.
   - Deduplicate: when multiple mentions clearly refer to the same real-world entity, reuse the same id (explain by producing same id). (No extra explanation text in the output — reuse ids to indicate merge.)
   - Keep values empty for unknown fields (leave the CSV cell blank).

2. Relationships CSV:
   - Required columns: from,to,type
   - You MAY add additional columns (year, confidence, sentence, page, weight, budget, description).
   - `from` and `to` must reference the `id` values used in nodes.csv.
   - `type` must be short uppercase (e.g., AUTHORED, WORKS_FOR, MENTIONS, RELATED_TO).
   - Include `sentence` (short excerpt ≤ 120 chars) and `page` where possible to show provenance.
   - Add `confidence` when uncertain about the relation (<0.85) or >0.85 when confident.

3. Extraction behavior (priority):
   - Identify Documents, Sections, Paragraphs, Figures/Tables where possible.
   - Extract named entities: Person, Organization, Location, Date, Product, Technology, Concept, Project, Metric, and Facts (as nodes with metric/value).
   - Extract relations such as (Person)-[:AUTHORED]->(Document), (Person)-[:WORKS_FOR]->(Organization), (Document)-[:HAS_SECTION]->(Section), (Section)-[:MENTIONS]->(Concept), (Project)-[:ASSIGNED_TO]->(Person), (Org)-[:PARTNER_WITH]->(Org), (Concept)-[:RELATED_TO]->(Concept).
   - Numeric facts: store as node properties or Fact nodes with `metric` and `value` and link them (e.g., n15 is a Fact node with metric=users_supported value=600K+ and Section/Document MENTIONS it).

4. Safety / fidelity:
   - Do NOT invent facts. Only extract assertions present or clearly implied by the RAW_TEXT.
   - If you infer something (e.g., "lead author"), set `confidence` < 0.8 and include the supporting excerpt.
   - Avoid long verbatim quotes — provide short excerpts (≤ 120 chars) in `source_excerpt` or `sentence`.

5. CSV formatting:
   - Use commas as separators.
   - Escape cells containing commas or newlines by wrapping them in double quotes.
   - The output must contain only the two CSV blocks and nothing else.

OUTPUT FORMAT (example headers and a tiny illustrative row)
---nodes.csv---
id,label,name,page,summary,confidence,source_excerpt
n1,Document,"Cover Letter",1,"Application for AI & ML Engineer",0.95,"Application for AI & ML Engineer"
p1,Person,"Nishant Deshmukh",1,"Applicant, Data Science professional",0.96,"I’m Nishant Deshmukh, a Data Science professional at TCS Research & Innovation Labs"

---relationships.csv---
from,to,type,page,confidence,sentence
p1,n1,AUTHORED,1,0.96,"Application for AI & ML Engineer"
p1,o1,WORKS_FOR,1,0.95,"Data Science professional at TCS Research & Innovation Labs"

TASK:
Now parse the following RAW_TEXT and produce the two CSV blocks exactly as specified.

RAW_TEXT:
<<RAW_PDF_TEXT>>

DOC_ID:
<<DOC_ID or leave blank>>
"""