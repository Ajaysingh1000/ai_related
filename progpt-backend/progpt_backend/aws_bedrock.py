import boto3
import numpy as np
from typing import List, Dict
import json


class TitanRAG:
    def __init__(
        self,
        aws_access_key_id: str,
        aws_secret_access_key: str,
        region: str = "us-east-1",
    ):
        self.bedrock = boto3.client(
            service_name='bedrock-runtime',
            region_name=region,
            aws_access_key_id=aws_access_key_id,
            aws_secret_access_key=aws_secret_access_key,
        )

    def generate_response(self, query: str, context: str) -> str:
        """Generate response using Titan text model with context"""
        prompt = f"""
### Context:
{context}

### Question:
{query}

### Instructions:
- Provide a well-structured answer based on the given context.
- If the context lacks sufficient information to answer the question, explicitly state that.
- Format the response using Markdown.
- Use bullet points, numbered lists, and proper headings where necessary.

### Answer:
"""

        body = json.dumps(
            {
                "inputText": prompt,
                "textGenerationConfig": {"maxTokenCount": 8000, "temperature": 0.7, "topP": 0.9},
            }
        )
        try:
            response = self.bedrock.invoke_model(modelId="amazon.titan-text-express-v1", body=body)
        except Exception as e:
            print(e)
        response_body = json.loads(response.get('body').read())
        return response_body.get('results')[0].get('outputText')
