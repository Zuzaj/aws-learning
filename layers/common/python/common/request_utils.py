import json

from common.errors import ValidationError


def get_path_id(event):
    return (event.get("pathParameters") or {}).get("id")


def get_query_param(event, name):
    return (event.get("queryStringParameters") or {}).get(name)


def parse_json_body(event):
    """Body as a dict. Empty body -> {}. Invalid JSON / non-object -> ValidationError."""
    raw = event.get("body")
    if raw is None or raw == "":
        return {}
    try:
        data = json.loads(raw)
    except json.JSONDecodeError:
        raise ValidationError("Invalid JSON")
    if not isinstance(data, dict):
        raise ValidationError("Request body must be a JSON object")
    return data


def get_user_arn(event):
    """Caller's IAM ARN when the route uses IAM auth; 'unknown' for open routes."""
    identity = (event.get("requestContext") or {}).get("identity") or {}
    return identity.get("userArn") or "unknown"
