import ollama
import re

from .sql_validator import validate_sql
from .db_connection import execute_query_dynamic
from .db_connection import get_foreign_keys
from .models import Chatbot, ChatSession, ChatMessage

from groq import Groq
import os

api_key = os.getenv("GROQ_API_KEY")

if not api_key:
    raise ValueError("GROQ_API_KEY not found. Check your .env file.")

client = Groq(api_key=api_key)


def format_error(message, sql=""):
    return {
        "session_id": None,
        "question": "",
        "sql": sql,
        "results": [],
        "answer": f"⚠️ {message}"
    }


# ------------------- SQL EXTRACTION -------------------
def extract_sql(text):

    # remove markdown code blocks
    text = re.sub(r"```.*?```", lambda m: m.group(0).replace("```", ""), text, flags=re.DOTALL)

    # find the first SELECT statement
    match = re.search(r"(SELECT[\s\S]*?;)", text, re.IGNORECASE)

    if match:
        return match.group(1).strip()

    # fallback
    lines = text.splitlines()
    for line in lines:
        if line.strip().lower().startswith("select"):
            return "\n".join(lines[lines.index(line):]).strip()

    return text.strip()

# ------------------- SCHEMA VALIDATION -------------------
def is_question_relevant_to_schema(question, bot):

    from .db_connection import format_schema_for_prompt_dynamic

    schema = format_schema_for_prompt_dynamic(bot)

    prompt = f"""
You are a database relevance classifier.

Determine if the question is likely answerable using the given schema.

Database Schema:
{schema}

Rules:
- Return ONLY "YES" or "NO"
- Be flexible (products ≈ Product table)
- YES → data-related questions
- NO → greetings, small talk, general knowledge

Examples:
"hi" → NO
"tell me a joke" → NO
"show top 5 products by price" → YES

Question:
{question}
"""

    response = client.chat.completions.create(
        model="llama-3.1-8b-instant",
        messages=[{"role": "user", "content": prompt}],
        temperature=0,
    )

    answer = response.choices[0].message.content.strip().upper()

    return "YES" in answer


# ------------------- SQL GENERATION -------------------
def generate_sql(question, bot, session):

    from .db_connection import format_schema_for_prompt_dynamic

    schema = format_schema_for_prompt_dynamic(bot)
    fks = get_foreign_keys()
    relationships = format_relationships(fks)

    question_lower = question.lower()

    followup_keywords = [
        "only", "filter", "from", "where", "with",
        "above", "those", "them", "that", "these"
    ]

    is_followup = any(word in question_lower for word in followup_keywords)

    context = get_last_context(session) if is_followup else None

    context_block = ""

    if context:
        context_block = f"""
    Previous Question:
    {context['question']}

    Previous SQL:
    {context['sql']}
"""

    prompt = f"""
    You are a SQL generator.

    Your task is to return ONLY a valid SQL Server query.

    DATABASE SCHEMA:
    {schema}
    RELATIONSHIPS:
    {relationships}

    {context_block}

    IMPORTANT:

    - If the current question is a follow-up, modify the previous SQL accordingly.
    - Do NOT start from scratch if previous SQL is provided.
    - Keep previous conditions unless the user changes them.
    - Add new filters if needed.

    STRICT RULES:

    - Use ONLY the relationships listed above to JOIN tables.
    - NEVER invent joins.
    - NEVER guess relationships.
    - If a relationship is not listed, DO NOT use it.
    - DO NOT explain anything.
    - DO NOT include words like:
    "correct", "incorrect", "however", "explanation"
    - DO NOT generate multiple queries.
    - DO NOT self-correct.
    - DO NOT analyze.
    - DO NOT include markdown or text.
    - Output ONLY SQL.
    - No explanation.
    - No multiple queries.  - Output ONLY SQL.
    - Use only tables and columns from schema.
    - Use proper JOINs if needed.
    - Avoid subqueries unless necessary.

    If the query cannot be formed using the schema:
    RETURN EXACTLY:
    INVALID_QUERY

    User Question:
    {question}
    """

    response = client.chat.completions.create(
    model="llama-3.3-70b-versatile",
    messages=[{"role": "user", "content": prompt}],
    temperature=0.1,
)

    raw_text = response.choices[0].message.content

   
    sql_query = extract_sql(raw_text)
    print("SCHEMA LENGTH:", len(schema))

    return sql_query


# ------------------- MAIN AI QUERY -------------------
import time

def run_ai_query(question, bot_id, session_id=None, user=None):  # ✅ ADD user

    start_total = time.time()

    if isinstance(question, dict):
        question = question.get("question", "")

    question = str(question)

    bot = Chatbot.objects.get(id=bot_id)

    from django.core.cache import cache
    from .db_connection import get_schema_dict_dynamic

    cache_key = f"schema_{bot.id}"

    schema = cache.get(cache_key)

    if not schema:
        schema = get_schema_dict_dynamic(bot)
        cache.set(cache_key, schema, timeout=3600)  # cache for 1 hour


    # BLOCK NON-DB / IRRELEVANT QUESTIONS
    if not is_question_relevant_to_schema(question, bot):
        return {
            "session_id": None,
            "question": question,
            "sql": "",
            "results": [],
            "answer": (
                "⚠️ I can only answer questions related to the connected database.\n\n"
                "Please ask about tables, records, or stored data."
            )
        }

    # ✅ SAFE SESSION HANDLING
    session = None

    if session_id:
        try:
            session = ChatSession.objects.get(
                id=session_id,
                user=user,          # ✅ FIXED
                chatbot=bot
            )
        except ChatSession.DoesNotExist:
            session = None

    if not session:
        session = ChatSession.objects.create(
            chatbot=bot,
            user=user            # ✅ FIXED (CRITICAL)
        )
        session.title = question[:40]
        session.save()

    # ✅ SAVE USER MESSAGE
    ChatMessage.objects.create(
        session=session,
        role="user",
        content=question
    )

    # ---------------- SQL GENERATION ----------------
    start = time.time()
       
    try:
        sql_query = generate_sql(question, bot, session)
        
        print("Final SQL:", sql_query)


        if "INVALID_QUERY" in sql_query:
         return format_error(
            "This question cannot be answered using the available database."
        )

        validate_sql(sql_query, schema)

    except ValueError as e:
        msg = str(e)

        if "Invalid column" in msg:
            return format_error(
                "The database does not contain the required information."
            )

        if "Invalid table" in msg:
            return format_error(
                "The required data table is not available in the database."
            )

        if "too complex" in msg:
            return format_error(
                "The query is too complex. Try simplifying your question."
            )

        return format_error("Invalid query generated.")

    except Exception:
       return format_error("Failed to generate SQL query.")


    print("SQL GENERATION:", round(time.time() - start, 2), "sec")

    # ---------------- EXECUTION ----------------
    start = time.time()
    max_attempts = 2
    attempt = 0
    last_error = None

    while attempt < max_attempts:
        try:
            results = execute_query_dynamic(bot, sql_query)
            print("RAW DB RESULT:", results)
            break

        except Exception as e:
            last_error = str(e)
            attempt += 1

            if attempt >= max_attempts:
                return {
                    "session_id": session.id,
                    "question": question,
                    "sql": sql_query,
                    "results": [],
                    "answer": f"⚠️ Query failed: {last_error}"
                }

            # 🔁 Try fixing SQL
            try:
                sql_query = fix_sql_query(question, sql_query, last_error, bot)
                validate_sql(sql_query, schema)
            except Exception as e:
                return format_error(
                    "The query could not be executed on the database.",
                    sql_query
                )
            if not results:
                return {
                    "session_id": session.id,
                    "question": question,
                    "sql": sql_query,
                    "results": [],
                    "answer": "No matching data found in the database."
                }
    print(" DB QUERY:", round(time.time() - start, 2), "sec")

    # ---------------- RESPONSE ----------------
    start = time.time()
    try:
        explanation = generate_natural_response(question, results)
    except Exception:
        explanation = "Response generated but explanation failed."

    print(" EXPLANATION:", round(time.time() - start, 2), "sec")
    print(" TOTAL TIME:", round(time.time() - start_total, 2), "sec")

    # ✅ SAVE BOT RESPONSE
    ChatMessage.objects.create(
        session=session,
        role="bot",
        content=explanation,
        sql_query=sql_query,
        results=results,
        is_error=True
    )

    return {
        "session_id": session.id,
        "question": question,
        "sql": sql_query,
        "results": results,
        "answer": explanation
    }

# ------------------- NATURAL RESPONSE -------------------
def generate_natural_response(question, results):

    prompt = f"""
    You are an intelligent database assistant.

    Convert the SQL result into a clear, natural, and human-friendly answer.

    Rules:
    - Do NOT mention SQL
    - Do NOT say "result shows"
    - Speak like a helpful assistant
    - If it's a count → say "There are X ..."
    - If empty → say "No matching data found"
    - Be concise but natural

    User Question:
    {question}

    SQL Result:
    {results}

    Answer:
    """
    if not results:
      return "No matching data found."

    response = client.chat.completions.create(
    model="llama-3.3-70b-versatile",
    messages=[{"role": "user", "content": prompt}],
    temperature=0.6,
)

    return response.choices[0].message.content

  


# ------------------- SQL FIX -------------------
def fix_sql_query(question, sql_query, error_message, bot):

    from .db_connection import format_schema_for_prompt_dynamic

    schema = format_schema_for_prompt_dynamic(bot)

    prompt = f"""
You are a SQL Server expert.

The following SQL query was generated for the user question but it failed.

User Question:
{question}

Database Schema:
{schema}

Original SQL Query:
{sql_query}

SQL Error:
{error_message}

Fix the SQL query so that it works correctly.
Return ONLY the corrected SQL query.
"""

    response = client.chat.completions.create(
    model="llama-3.3-70b-versatile",
    messages=[{"role": "user", "content": prompt}],
    temperature=0.1,
)

    corrected_sql = extract_sql(response.choices[0].message.content)
    return corrected_sql

def format_relationships(fks):
    relations = []

    for fk in fks:
        relations.append(
            f"{fk['ReferencedTable']}.{fk['ReferencedColumn']} = "
            f"{fk['ParentTable']}.{fk['ParentColumn']}"
        )

    return "\n".join(f"- {r}" for r in relations)

from chatbot.models import ChatMessage

def get_last_context(session):
    last_msg = (
        ChatMessage.objects
        .filter(session=session, role="bot", is_error=False)
        .exclude(sql_query__isnull=True)
        .exclude(sql_query="")
        .order_by('-created_at')
        .first()
    )

    if not last_msg:
        return None

    return {
        "question": last_msg.content,
        "sql": last_msg.sql_query
    }