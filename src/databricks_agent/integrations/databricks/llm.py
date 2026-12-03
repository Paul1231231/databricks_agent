import os

from openai import OpenAI

client = OpenAI(
  api_key=os.environ.get("DATABRICKS_TOKEN"),
  base_url=os.environ.get("DATABRICKS_LLM_ENDPOINT"),
)

response = client.responses.create(
  model="system.ai.claude-haiku-5-5",
  max_output_tokens=256,
  input=[
    {"role": "user", "content": [{"type": "input_text", "text": "Hello!"}]},
    {"role": "assistant", "content": [{"type": "output_text", "text": "Hello! How can I assist you today?"}]},
    {"role": "user", "content": [{"type": "input_text", "text": "What is Databricks?"}]},
  ],
)

print(response.output[0].content[0].text)