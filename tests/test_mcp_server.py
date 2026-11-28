import pytest
from fastmcp.exceptions import ToolError


@pytest.mark.asyncio
async def test_connect(client):
    """Test that the client connects using the latest protocol version.

    (`ping` was removed in protocol version 2026-07-28.)
    """
    async with client:
        assert client.is_connected()
        assert client.protocol_version == "2026-07-28"


@pytest.mark.asyncio
async def test_list_tools(client):
    """Test that the server lists available tools."""
    async with client:
        tools = await client.list_tools()
        assert len(tools) > 0
        tool_names = [tool.name for tool in tools]
        assert "stuttgart_ical2json" in tool_names


@pytest.mark.asyncio
async def test_valid_street_exact_match(client):
    """Test with a valid street name that matches exactly."""
    async with client:
        result = await client.call_tool(
            "stuttgart_ical2json", {"street": "Aachener Str.", "streetnr": "1"}
        )
        assert result.content is not None
        assert len(result.content) > 0
        # TextContent has a 'text' attribute that contains the JSON
        import json

        content = json.loads(result.content[0].text)
        assert "street" in content
        assert "streetnr" in content
        assert "dates" in content
        assert content["street"] == "Aachener Str."
        assert content["streetnr"] == "1"
        assert isinstance(content["dates"], list)


@pytest.mark.asyncio
async def test_normalized_street_name(client):
    """Test with long form street name (Straße -> Str.)."""
    async with client:
        result = await client.call_tool(
            "stuttgart_ical2json", {"street": "Aachener Straße", "streetnr": "1"}
        )
        assert result.content is not None
        assert len(result.content) > 0
        import json

        content = json.loads(result.content[0].text)
        # Should be normalized to "Aachener Str."
        assert content["street"] == "Aachener Str."
        assert content["streetnr"] == "1"


@pytest.mark.asyncio
async def test_fuzzy_match_street_name(client):
    """Test fuzzy matching with a typo in street name."""
    async with client:
        result = await client.call_tool(
            "stuttgart_ical2json", {"street": "Aachenr Str.", "streetnr": "1"}
        )
        assert result.content is not None
        assert len(result.content) > 0
        import json

        content = json.loads(result.content[0].text)
        # Should match to "Aachener Str."
        assert content["street"] == "Aachener Str."


@pytest.mark.asyncio
async def test_invalid_street_number(client):
    """Test with an invalid street number."""
    async with client:
        with pytest.raises(ToolError) as exc_info:
            await client.call_tool(
                "stuttgart_ical2json", {"street": "Aachener Str.", "streetnr": "999"}
            )
        # Check that the error message mentions valid numbers
        assert "Invalid street number" in str(exc_info.value)
        assert "999" in str(exc_info.value)


@pytest.mark.asyncio
async def test_invalid_street_name(client):
    """Test with a completely invalid street name."""
    async with client:
        with pytest.raises(ToolError) as exc_info:
            await client.call_tool(
                "stuttgart_ical2json",
                {"street": "NonexistentStreetXYZ", "streetnr": "1"},
            )
        # Should raise an error with suggestions
        assert "Invalid street name" in str(exc_info.value)
        assert "Did you mean" in str(exc_info.value)
