#!/bin/bash

# Restart API script for fair_review

echo "Checking for existing process on port 8502..."
PID=$(lsof -ti :8502)

if [ -n "$PID" ]; then
    echo "Found process $PID, killing it..."
    kill -9 $PID
    sleep 2
    echo "Process killed."
else
    echo "No process found on port 8502."
fi

echo "Starting API server..."
nohup python api.py > api.log 2>&1 &
NEW_PID=$!
echo "API started with PID: $NEW_PID"

sleep 2

echo "Checking API status..."
tail -n 10 api.log

echo ""
echo "API restart complete. Check api.log for details."
