import multiprocessing
import time

import pytest
from fastmcp import Client


def run_server():
    """Run the MCP server in a separate process."""
    import sys
    from pathlib import Path

    # Add app directory to path
    app_path = Path(__file__).parent.parent / "app"
    sys.path.insert(0, str(app_path))

    from main import mcp

    mcp.run(transport="streamable-http", host="127.0.0.1", port=8000, stateless_http=True)


@pytest.fixture(scope="session")
def server():
    """Start MCP server for testing session."""
    proc = multiprocessing.Process(target=run_server, daemon=True)
    proc.start()

    # Wait for server to start
    time.sleep(2)

    yield

    # Cleanup
    proc.terminate()
    proc.join(timeout=5)
    if proc.is_alive():
        proc.kill()


@pytest.fixture
def client(server):
    """Create a client pointing to localhost MCP server."""
    return Client("http://127.0.0.1:8000/mcp")
