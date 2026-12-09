import os
from dotenv import load_dotenv

load_dotenv()

LLM_BASE_URL = os.getenv("LLM_BASE_URL", "http://localhost:11434/v1")
LLM_API_KEY = os.getenv("LLM_API_KEY", "ollama")
PRIMARY_MODEL = os.getenv("PRIMARY_MODEL", "qwen2.5:7b")
SECONDARY_MODEL = os.getenv("SECONDARY_MODEL", "llama3.1:8b")
DB_PATH = os.getenv("DB_PATH", "data/pet_grooming.db")
LOG_PATH = os.getenv("LOG_PATH", "logs/final_eval_log.jsonl")

TOKEN_BUDGET = {
    "total_max": 4096,
    "system_prompt": 750,
    "policy_context": 300,
    "long_term_memory": 500,
    "short_term_history": 1446,
    "user_and_tools": 500,
    "reserved_output": 600,
}

MODEL_PRICING_PER_1M = {
    "gpt-4o-mini": {"input": 0.15, "output": 0.60},
    "gpt-4.1-mini": {"input": 0.40, "output": 1.60},
    "llama-3.3-70b-versatile": {"input": 0.59, "output": 0.79},
    "llama-3.1-8b-instant": {"input": 0.05, "output": 0.08},
    "gemini-2.5-flash": {"input": 0.15, "output": 0.60},
    "gemini-2.5-flash-lite": {"input": 0.075, "output": 0.30},
    "qwen2.5:7b": {"input": 0.08, "output": 0.08},
    "llama3.1:8b": {"input": 0.08, "output": 0.08},
}
