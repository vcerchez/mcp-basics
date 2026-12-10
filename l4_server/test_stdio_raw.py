"""
Minimal raw-JSON-RPC test harness for research_server.py over stdio.

This manually performs the exact subprocess + stdin/stdout exchange that
MCP clients (like the MCP Inspector or Claude Desktop) do under the hood.
"""

import json
import subprocess
import sys


def send(proc: subprocess.Popen, payload: dict) -> None:
    line = json.dumps(payload)
    print(f"\n>>> CLIENT -> SERVER (stdin):\n{json.dumps(payload, indent=2)}")
    assert proc.stdin is not None
    proc.stdin.write(line + "\n")
    proc.stdin.flush()


def recv(proc: subprocess.Popen) -> dict:
    assert proc.stdout is not None
    raw = proc.stdout.readline()
    if not raw:
        raise RuntimeError("Server closed stdout unexpectedly")
    msg = json.loads(raw)
    print(f"\n<<< SERVER -> CLIENT (stdout):\n{json.dumps(msg, indent=2)}")
    return msg


def main() -> None:
    # Spawn the MCP server exactly the way Inspector / Claude Desktop would
    proc = subprocess.Popen(
        ["uv", "run", "research_server.py"],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )

    try:
        # 1. MCP Handshake: initialize
        send(
            proc,
            {
                "jsonrpc": "2.0",
                "id": 1,
                "method": "initialize",
                "params": {
                    "protocolVersion": "2024-11-05",
                    "capabilities": {},
                    "clientInfo": {"name": "raw-stdio-tester", "version": "0.1.0"},
                },
            },
        )
        recv(proc)

        # 2. Confirm initialization (notification = no "id", no response expected)
        send(
            proc,
            {
                "jsonrpc": "2.0",
                "method": "notifications/initialized",
            },
        )

        # 3. Tool Discovery: tools/list
        send(
            proc,
            {
                "jsonrpc": "2.0",
                "id": 2,
                "method": "tools/list",
                "params": {},
            },
        )
        recv(proc)

        # 4. Tool Execution: tools/call -> search_papers
        send(
            proc,
            {
                "jsonrpc": "2.0",
                "id": 3,
                "method": "tools/call",
                "params": {
                    "name": "search_papers",
                    "arguments": {"topic": "mcp protocol", "max_results": 2},
                },
            },
        )
        search_resp = recv(proc)

        # Extract the first paper ID from the tool result
        content_blocks = search_resp["result"]["content"]
        first_paper_id = content_blocks[0]["text"]

        # 5. Tool Execution: tools/call -> extract_info
        send(
            proc,
            {
                "jsonrpc": "2.0",
                "id": 4,
                "method": "tools/call",
                "params": {
                    "name": "extract_info",
                    "arguments": {"paper_id": first_paper_id},
                },
            },
        )
        recv(proc)

    finally:
        # Closing stdin signals EOF to a stdio MCP server so it shuts down cleanly
        if proc.stdin:
            proc.stdin.close()
        stderr_output = proc.stderr.read() if proc.stderr else ""
        proc.wait(timeout=10)
        if stderr_output.strip():
            print(f"\n--- SERVER STDERR (logs, separate from JSON-RPC) ---\n{stderr_output.strip()}")


if __name__ == "__main__":
    main()
