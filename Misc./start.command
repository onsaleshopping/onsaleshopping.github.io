#!/bin/bash
# Double-click to start the website. Close the window to stop it.
cd "$(dirname "$0")" || exit 1
(sleep 1; open "http://localhost:8000") &
exec /usr/bin/python3 server.py
