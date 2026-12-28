"""Only fixed labels and validated API field paths may reach persistent job errors."""

import re

_STATUSES = set(
    "INVALID_ARGUMENT FAILED_PRECONDITION OUT_OF_RANGE UNAUTHENTICATED PERMISSION_DENIED "
    "RESOURCE_EXHAUSTED NOT_FOUND DEADLINE_EXCEEDED UNAVAILABLE INTERNAL UNKNOWN "
    "CANCELLED ABORTED UNIMPLEMENTED ALREADY_EXISTS DATA_LOSS".split()
)
_REASONS = set(
    "API_KEY_INVALID API_KEY_EXPIRED API_KEY_SERVICE_BLOCKED API_KEY_HTTP_REFERRER_BLOCKED "
    "API_KEY_IP_ADDRESS_BLOCKED SERVICE_DISABLED BILLING_DISABLED CONSUMER_INVALID "
    "ACCESS_TOKEN_SCOPE_INSUFFICIENT RATE_LIMIT_EXCEEDED QUOTA_EXCEEDED "
    "INVALID_ARGUMENT INVALID_VALUE FIELD_REQUIRED REQUIRED UNKNOWN_FIELD "
    "UNSUPPORTED_FIELD INVALID_JSON_PAYLOAD MODEL_NOT_FOUND LOCATION_POLICY_VIOLATED".split()
)
# Names from request structure and ClipAI response schemas only. Never echo arbitrary map keys.
_FIELDS = set(
    "generatecontentrequest request model contents parts text role inlinedata mimetype data "
    "systeminstruction generationconfig temperature maxoutputtokens topk topp "
    "responsemimetype responseschema responsejsonschema thinkingconfig thinkingbudget "
    "safetysettings tools toolconfig properties items required type enum format anyof "
    "additionalproperties propertyordering minimum maximum minitems maxitems minlength "
    "maxlength $defs $ref candidates first last anchor evidence categories title hook "
    "strengths weaknesses incomplete misleading uncertainty rubric progression payoff "
    "clarity share delivery visual tiktok reels shorts".split()
)
_HINTS = (
    ("api key not valid", "Check the API key in the local configuration."),
    ("api key expired", "Check the API key expiry."),
    ("user location is not supported", "Provider reports an unsupported location."),
    ("free tier is not available", "Provider reports free-tier unavailability. Stop here."),
    ("unknown name", "Check for an unknown request field."),
    ("too many states", "Check response schema complexity."),
    ("invalid json payload", "Check JSON fields against the model's request format."),
    ("token count", "Check input length against model token limits."),
    ("response_schema", "Check structured output schema support."),
    ("response_json_schema", "Check JSON schema support."),
)


def _field(value):
    if not isinstance(value, str) or not 0 < len(value) <= 140:
        return None
    # Google also formats schema map entries as properties[candidates].
    value = re.sub(r"properties\[([a-zA-Z_]+)\]", r"properties.\1", value)
    for piece in value.split("."):
        match = re.fullmatch(r"([a-zA-Z$][a-zA-Z_]*)(?:\[[0-9]{1,4}\])?", piece)
        if not match or match[1].replace("_", "").lower() not in _FIELDS:
            return None
    return value


def _dict(value):
    return value if isinstance(value, dict) else {}


def _items(value):
    return value[:16] if isinstance(value, list) else []


def http_code(exc):
    details = _dict(getattr(exc, "details", None))
    for code in (
        getattr(exc, "code", None),
        getattr(getattr(exc, "response", None), "status_code", None),
        _dict(details.get("error", details)).get("code"),
    ):
        if isinstance(code, (str, int)) and re.fullmatch("[45][0-9]{2}", str(code)):
            return int(code)
    return None


def diagnostic(exc, code):
    if code is None:
        return "Gemini connection failed. Check the network before resuming."
    raw = getattr(exc, "details", None)
    error = _dict(_dict(raw).get("error", raw))
    status = getattr(exc, "status", None) or error.get("status")
    labels = [f"Gemini HTTP {code}"]
    if isinstance(status, str) and status in _STATUSES:
        labels.append(status)
    fields = []
    messages = [getattr(exc, "message", None), error.get("message")]

    def add_reason(item):
        reason = item.get("reason")
        if isinstance(reason, str) and reason in _REASONS and reason not in labels and len(labels) < 5:
            labels.append(reason)

    for detail in [error, *_items(error.get("details", raw))]:
        item = _dict(detail)
        add_reason(item)
        for row in _items(item.get("fieldViolations", item.get("field_violations"))):
            add_reason(_dict(row))
            path = _field(_dict(row).get("field"))
            if path and path not in fields and len(fields) < 3:
                fields.append(path)
            messages.append(_dict(row).get("description"))
    for message in messages:
        if not isinstance(message, str) or len(fields) >= 3:
            continue
        # Some responses give a location only in a quoted "at" clause.
        for match in re.finditer(r"""\bat ['"]([^'"]{1,140})['"]""", message[:1024]):
            path = _field(match[1])
            if path and path not in fields:
                fields.append(path)
                break
    if fields:
        labels.append("Check fields " + ", ".join(fields))
    if code == 429:
        headers = getattr(getattr(exc, "response", None), "headers", None)
        after = headers.get("retry-after") if callable(getattr(headers, "get", None)) else None
        hint = "Provider rate limit. " + (
            f"Retry after {int(after)}s."
            if isinstance(after, str) and re.fullmatch("[0-9]{1,6}", after)
            else "Check AI Studio before resuming."
        )
    elif code == 504:
        hint = "Provider gateway timeout. Check availability before resuming."
    else:
        text = " ".join(m[:1024].lower() for m in messages if isinstance(m, str))
        hint = next((hint for phrase, hint in _HINTS if phrase in text), None)
        if not hint:
            hint = {
                400: "Review request fields and model requirements before resuming.",
                401: "Check API credentials.",
                403: "Check project access and key restrictions.",
                404: "Check the configured model and endpoint.",
            }.get(code, "Check provider availability before resuming.")
    return " · ".join(labels) + ". " + hint
