import os

from langchain_classic import hub
from langchain_classic.agents import create_react_agent
from langchain_ollama import ChatOllama

OLLAMA_BASE_URL = os.getenv("OLLAMA_BASE_URL", "http://localhost:11434")

local_llm = "llama3:8b"
local_llm_small = "llama3:8b"

llm = ChatOllama(model=local_llm, temperature=0.5, base_url=OLLAMA_BASE_URL)
small_llm = ChatOllama(model=local_llm_small, temperature=0.5, base_url=OLLAMA_BASE_URL)
prompt = hub.pull("hwchase17/react")

agent_runnable = create_react_agent(llm, [], prompt)