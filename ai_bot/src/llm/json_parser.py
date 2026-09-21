"""Robust JSON parser for LLM responses with fallback strategies."""

import json
import logging
import re
from typing import Any, Dict, Optional

logger = logging.getLogger(__name__)


def extract_json_from_response(
    response: str, expected_fields: Optional[Dict[str, Any]] = None
) -> Dict[str, Any]:
    """Extract JSON from LLM response using multiple strategies.

    Strategies (in order):
    1. Try direct JSON parse
    2. Extract JSON from code blocks (```json ... ```)
    3. Extract JSON from triple pipes (|||...|||)
    4. Extract JSON from triple braces ({{{...}}})
    5. Extract JSON between markers (JSON_START...JSON_END)
    6. Find first {...} or [...] in response
    7. Build JSON from regex patterns for expected fields

    Args:
        response: Raw LLM response text
        expected_fields: Optional dict of field_name -> default_value for fallback

    Returns:
        Parsed JSON dict, or dict with error field if all strategies fail
    """
    if not response or not response.strip():
        logger.warning("Empty response received")
        return expected_fields or {"error": "Empty response"}

    response = response.strip()

    try:
        return json.loads(response)
    except json.JSONDecodeError:
        pass

    code_block_pattern = r"```(?:json)?\s*(\{.*?\})\s*```"
    match = re.search(code_block_pattern, response, re.DOTALL | re.IGNORECASE)
    if match:
        try:
            return json.loads(match.group(1))
        except json.JSONDecodeError as e:
            logger.debug(f"Code block JSON parse failed: {e}")

    triple_pipe_pattern = r"\|\|\|(.*?)\|\|\|"
    match = re.search(triple_pipe_pattern, response, re.DOTALL)
    if match:
        try:
            return json.loads(match.group(1))
        except json.JSONDecodeError as e:
            logger.debug(f"Triple pipe JSON parse failed: {e}")

    triple_brace_pattern = r"\{\{\{(.*?)\}\}\}"
    match = re.search(triple_brace_pattern, response, re.DOTALL)
    if match:
        try:
            return json.loads(match.group(1))
        except json.JSONDecodeError as e:
            logger.debug(f"Triple brace JSON parse failed: {e}")

    marker_pattern = r"JSON_START\s*(\{.*?\})\s*JSON_END"
    match = re.search(marker_pattern, response, re.DOTALL | re.IGNORECASE)
    if match:
        try:
            return json.loads(match.group(1))
        except json.JSONDecodeError as e:
            logger.debug(f"Marker JSON parse failed: {e}")

    try:
        start_idx = response.find("{")
        if start_idx != -1:
            brace_count = 0
            for i, char in enumerate(response[start_idx:], start=start_idx):
                if char == "{":
                    brace_count += 1
                elif char == "}":
                    brace_count -= 1
                    if brace_count == 0:
                        json_str = response[start_idx : i + 1]
                        return json.loads(json_str)
    except (json.JSONDecodeError, ValueError) as e:
        logger.debug(f"Brace extraction JSON parse failed: {e}")

    if expected_fields:
        result = {}
        logger.warning(
            f"Falling back to regex extraction for response: {response[:200]}"
        )

        for field_name, default_value in expected_fields.items():
            value = _extract_field_value(response, field_name, default_value)
            result[field_name] = value

        return result

    logger.error(f"Failed to extract JSON from response: {response[:200]}...")
    return {
        "error": "Failed to parse JSON",
        "raw_response": response[:500],
        **(expected_fields or {}),
    }


def _extract_field_value(text: str, field_name: str, default_value: Any) -> Any:
    """Extract a single field value from unstructured text using regex.

    Args:
        text: Text to search
        field_name: Field name to look for
        default_value: Default value (used to determine type)

    Returns:
        Extracted value or default if not found
    """

    if isinstance(default_value, bool):
        pattern = rf'{field_name}["\s:]*\s*(true|false)'
        match = re.search(pattern, text, re.IGNORECASE)
        if match:
            return match.group(1).lower() == "true"
        return default_value

    if isinstance(default_value, (int, float)):
        pattern = rf'{field_name}["\s:]*\s*([0-9.]+)'
        match = re.search(pattern, text, re.IGNORECASE)
        if match:
            try:
                return (
                    float(match.group(1))
                    if isinstance(default_value, float)
                    else int(match.group(1))
                )
            except ValueError:
                pass
        return default_value

    if isinstance(default_value, str):
        pattern = rf'{field_name}["\s:]*\s*["\']([^"\']+)["\']'
        match = re.search(pattern, text, re.IGNORECASE)
        if match:
            return match.group(1)

        pattern = rf'{field_name}["\s:]*\s*([^\n,}}]+)'
        match = re.search(pattern, text, re.IGNORECASE)
        if match:
            return match.group(1).strip()

        return default_value

    if isinstance(default_value, list):
        pattern = rf'{field_name}["\s:]*\s*\[(.*?)\]'
        match = re.search(pattern, text, re.IGNORECASE | re.DOTALL)
        if match:
            items_str = match.group(1)

            items = re.findall(r'["\']([^"\']+)["\']', items_str)
            if items:
                return items
        return default_value

    if isinstance(default_value, dict):
        return default_value

    if default_value is None:
        pattern = rf'{field_name}["\s:]*\s*(null|None|nil)'
        match = re.search(pattern, text, re.IGNORECASE)
        if match:
            return None

        pattern = rf'{field_name}["\s:]*\s*["\']([^"\']+)["\']'
        match = re.search(pattern, text, re.IGNORECASE)
        if match:
            return match.group(1)

    return default_value


def validate_json_fields(
    data: Dict[str, Any], required_fields: Dict[str, type]
) -> bool:
    """Validate that JSON has required fields with correct types.

    Args:
        data: JSON data to validate
        required_fields: Dict of field_name -> expected_type

    Returns:
        True if all required fields present with correct types
    """
    for field, expected_type in required_fields.items():
        if field not in data:
            logger.warning(f"Missing required field: {field}")
            return False

        if not isinstance(data[field], expected_type) and data[field] is not None:
            logger.warning(
                f"Field {field} has wrong type. Expected {expected_type}, got {type(data[field])}"
            )
            return False

    return True
