# chatbot/db_connection.py

import pyodbc

def get_connection():

    conn = pyodbc.connect(
        "DRIVER={ODBC Driver 18 for SQL Server};"
        "SERVER=localhost\\SQLEXPRESS02;"
        "DATABASE=SalesDB;"
        "Trusted_Connection=yes;"
        "TrustServerCertificate=yes;"
    )

    return conn

def test_connection():
    conn = get_connection()
    cursor = conn.cursor()

    cursor.execute("SELECT GETDATE()")

    result = cursor.fetchone()

    cursor.close()
    conn.close()

    return result

from decimal import Decimal


def execute_query(query):

    conn = get_connection()
    cursor = conn.cursor()

    cursor.execute(query)

    columns = [column[0] for column in cursor.description]
    rows = cursor.fetchall()

    results = []

    for row in rows:
        row_dict = {}

        for col, val in zip(columns, row):

            # convert Decimal to float
            if isinstance(val, Decimal):
                val = float(val)

            row_dict[col] = val

        results.append(row_dict)

    cursor.close()
    conn.close()

    return results

def execute_query_dynamic(bot, query):

    conn = get_connection_dynamic(bot)
    cursor = conn.cursor()

    from decimal import Decimal
    import datetime

    try:
        cursor.execute(query)

        columns = [column[0] for column in cursor.description]
        rows = cursor.fetchall()

        results = []

        for row in rows:
            row_dict = {}

            for col, val in zip(columns, row):

                if isinstance(val, Decimal):
                    val = float(val)

                elif isinstance(val, (datetime.date, datetime.datetime)):
                    val = str(val)

                row_dict[col] = val

            results.append(row_dict)

        return results

    finally:
        # 🔥 ALWAYS CLOSE (even if error happens)
        cursor.close()
        conn.close()
def get_tables():

    query = """
    SELECT TABLE_NAME
    FROM INFORMATION_SCHEMA.TABLES
    WHERE TABLE_TYPE = 'BASE TABLE'
    """

    return execute_query(query)

def get_columns(table_name):

    conn = get_connection()
    cursor = conn.cursor()

    try:
        cursor.execute("""
        SELECT COLUMN_NAME
        FROM INFORMATION_SCHEMA.COLUMNS
        WHERE TABLE_NAME = ?
        """, table_name)

        columns = [column[0] for column in cursor.description]
        rows = cursor.fetchall()

        results = []

        for row in rows:
            row_dict = {}

            for col, val in zip(columns, row):
                row_dict[col] = val

            results.append(row_dict)

        return results

    finally:
        cursor.close()
        conn.close()

def get_database_schema():

    schema = {}

    tables = get_tables()

    for table in tables:
        table_name = table["TABLE_NAME"]

        columns = get_columns(table_name)

        column_list = [col["COLUMN_NAME"] for col in columns]

        schema[table_name] = column_list

    return schema

# global cache
SCHEMA_CACHE = None
def format_schema_for_prompt():

    global SCHEMA_CACHE

    if SCHEMA_CACHE is None:

        schema = get_database_schema()
        foreign_keys = get_foreign_keys()

        schema_text = "Database Schema:\n\n"

        for table, columns in schema.items():
            column_list = ", ".join(columns)
            schema_text += f"{table}({column_list})\n"

        schema_text += "\nTable Relationships:\n"

        for fk in foreign_keys:
            schema_text += (
                f"{fk['ParentTable']}.{fk['ParentColumn']} "
                f"→ {fk['ReferencedTable']}.{fk['ReferencedColumn']}\n"
            )

        SCHEMA_CACHE = schema_text

    return SCHEMA_CACHE

def format_schema_for_prompt_dynamic(bot):

    conn = get_connection_dynamic(bot)

    cursor = conn.cursor()

    query = """
    SELECT TABLE_NAME
    FROM INFORMATION_SCHEMA.TABLES
    WHERE TABLE_TYPE='BASE TABLE'
    """

    cursor.execute(query)

    tables = cursor.fetchall()

    schema_text = "Database Schema:\n\n"

    for table in tables:

        table_name = table[0]

        cursor.execute(f"""
        SELECT COLUMN_NAME
        FROM INFORMATION_SCHEMA.COLUMNS
        WHERE TABLE_NAME='{table_name}'
        """)

        columns = cursor.fetchall()

        column_list = ", ".join([c[0] for c in columns])

        schema_text += f"{table_name}({column_list})\n"

    cursor.close()
    conn.close()

    return schema_text

def get_foreign_keys():

    query = """
    SELECT 
        fk.name AS FK_Name,
        tp.name AS ParentTable,
        cp.name AS ParentColumn,
        tr.name AS ReferencedTable,
        cr.name AS ReferencedColumn
    FROM sys.foreign_keys fk
    INNER JOIN sys.foreign_key_columns fkc
        ON fk.object_id = fkc.constraint_object_id
    INNER JOIN sys.tables tp
        ON fkc.parent_object_id = tp.object_id
    INNER JOIN sys.columns cp
        ON fkc.parent_object_id = cp.object_id
        AND fkc.parent_column_id = cp.column_id
    INNER JOIN sys.tables tr
        ON fkc.referenced_object_id = tr.object_id
    INNER JOIN sys.columns cr
        ON fkc.referenced_object_id = cr.object_id
        AND fkc.referenced_column_id = cr.column_id
    """

    return execute_query(query)

def get_connection_dynamic(bot):

    password = bot.get_password()
    if bot.username and password:

        conn_string = (
            "DRIVER={ODBC Driver 18 for SQL Server};"
            f"SERVER={bot.server};"
            f"DATABASE={bot.database_name};"
            f"UID={bot.username};"
            f"PWD={password};"
            "TrustServerCertificate=yes;"
        )

    else:

        conn_string = (
            "DRIVER={ODBC Driver 18 for SQL Server};"
            f"SERVER={bot.server};"
            f"DATABASE={bot.database_name};"
            "Trusted_Connection=yes;"
            "TrustServerCertificate=yes;"
        )

    return pyodbc.connect(conn_string)

def get_schema_dict_dynamic(bot):
    """
    Returns schema as:
    {
        "Table1": ["col1", "col2"],
        "Table2": ["col1", "col2"]
    }
    """

    conn = get_connection_dynamic(bot)
    cursor = conn.cursor()

    try:
        # Step 1: Get all tables
        cursor.execute("""
            SELECT TABLE_NAME
            FROM INFORMATION_SCHEMA.TABLES
            WHERE TABLE_TYPE = 'BASE TABLE'
        """)

        tables = cursor.fetchall()

        schema = {}

        # Step 2: Get columns for each table
        for table in tables:
            table_name = table[0]

            cursor.execute("""
                SELECT COLUMN_NAME
                FROM INFORMATION_SCHEMA.COLUMNS
                WHERE TABLE_NAME = ?
            """, table_name)

            columns = cursor.fetchall()

            schema[table_name] = [col[0] for col in columns]

        return schema

    finally:
        # ✅ ALWAYS close connection (even if error happens)
        cursor.close()
        conn.close()
