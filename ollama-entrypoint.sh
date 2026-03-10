#!/bin/sh

echo "[entrypoint] Starting Ollama server in background..."
# Send ollama serve logs to stderr so they don't mix with our progress echoes
ollama serve 2>&1 &
OLLAMA_PID=$!

echo "[entrypoint] Waiting for Ollama API to be ready..."
until ollama list > /dev/null 2>&1; do
  sleep 2
done
echo "[entrypoint] Ollama API is up."

echo "[entrypoint] Checking if llama3:8b is already present..."
if ollama show llama3:8b > /dev/null 2>&1; then
  echo "[entrypoint] llama3:8b already present, skipping pull."
else
  echo "[entrypoint] llama3:8b not found — starting pull (this may take a while on first run)..."
  ollama pull llama3:8b
  PULL_EXIT=$?
  if [ "$PULL_EXIT" -eq 0 ]; then
    echo "[entrypoint] llama3:8b pull complete."
  else
    echo "[entrypoint] ERROR: ollama pull failed with exit code $PULL_EXIT"
  fi
fi

echo "[entrypoint] Model ready. Waiting on Ollama server (PID $OLLAMA_PID)..."
wait $OLLAMA_PID
