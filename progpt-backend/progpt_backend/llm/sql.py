DELETE_EMBEDDINGS_QUERY = """
    DELETE FROM langchain_pg_embedding
    WHERE collection_id = (
        SELECT uuid FROM langchain_pg_collection
        WHERE name = '{collection_name}'
    )
    AND cmetadata->>'project_id' = '{project_id}'
    AND cmetadata->>'data_source_id' = '{data_id}';
"""


DELETE_PROJECT_EMBEDDINGS_QUERY = """
    DELETE FROM langchain_pg_embedding
    WHERE collection_id = (
        SELECT uuid FROM langchain_pg_collection
        WHERE name = '{collection_name}'
    )
    AND cmetadata->>'project_id' = '{project_id}';
"""


"""
    DELETE FROM langchain_pg_collection
    WHERE name = '{name}';
"""

# here name = Project_id
