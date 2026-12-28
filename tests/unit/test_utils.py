import json
from decimal import Decimal

import pytest

from common.errors import ConflictError, NotFoundError, ValidationError
from common.request_utils import get_path_id, get_query_param, get_user_arn, parse_json_body
from common.response_utils import (
    create_error_response,
    create_success_response,
    handle_errors,
)


def test_success_response_serializes_decimal_as_number():
    res = create_success_response(200, {"price": Decimal("12.99")})
    assert json.loads(res["body"]) == {"price": 12.99}
    assert res["headers"]["Access-Control-Allow-Origin"] == "*"


def test_whole_decimals_serialize_as_integers():
    body = json.loads(create_success_response(200, {"version": Decimal("3"), "price": Decimal("25")})["body"])
    assert body == {"version": 3, "price": 25}
    assert isinstance(body["version"], int)


def test_success_response_keeps_empty_list_valid_json():
    assert create_success_response(200, [])["body"] == "[]"


def test_success_response_without_data_has_empty_body():
    assert create_success_response(204)["body"] == ""


def test_error_response_shape():
    res = create_error_response(404, "Product not found")
    assert res["statusCode"] == 404
    assert json.loads(res["body"]) == {"error": "Product not found"}
    assert res["headers"]["Content-Type"] == "application/json"


def test_handle_errors_maps_validation_error_to_400():
    @handle_errors
    def h(event, context):
        raise ValidationError("title is required")

    res = h({}, None)
    assert res["statusCode"] == 400
    assert json.loads(res["body"]) == {"error": "title is required"}


def test_handle_errors_maps_not_found_to_404():
    @handle_errors
    def h(event, context):
        raise NotFoundError("Product with id x does not exist")

    res = h({}, None)
    assert res["statusCode"] == 404
    assert json.loads(res["body"]) == {"error": "Product with id x does not exist"}


def test_handle_errors_maps_conflict_to_409():
    @handle_errors
    def h(event, context):
        raise ConflictError("already exists")

    assert h({}, None)["statusCode"] == 409


def test_handle_errors_maps_anything_else_to_generic_500():
    @handle_errors
    def h(event, context):
        raise RuntimeError("db password is hunter2")

    res = h({}, None)
    assert res["statusCode"] == 500
    assert "hunter2" not in res["body"]


def test_handle_errors_passes_normal_responses_through():
    @handle_errors
    def h(event, context):
        return create_success_response(200, {"ok": True})

    assert h({}, None)["statusCode"] == 200


def test_get_path_id_and_query_param_tolerate_nulls():
    assert get_path_id({"pathParameters": None}) is None
    assert get_path_id({}) is None
    assert get_path_id({"pathParameters": {"id": "x"}}) == "x"
    assert get_query_param({"queryStringParameters": None}, "category") is None
    assert get_query_param({"queryStringParameters": {"category": "A"}}, "category") == "A"


@pytest.mark.parametrize("body", [None, ""])
def test_parse_json_body_empty_is_empty_dict(body):
    assert parse_json_body({"body": body}) == {}


def test_parse_json_body_valid():
    assert parse_json_body({"body": '{"a": 1}'}) == {"a": 1}


@pytest.mark.parametrize("body", ["{nope", "[1, 2]", '"text"', "5"])
def test_parse_json_body_rejects_invalid_or_non_object(body):
    with pytest.raises(ValidationError):
        parse_json_body({"body": body})


def test_get_user_arn():
    event = {"requestContext": {"identity": {"userArn": "arn:aws:iam::1:user/a"}}}
    assert get_user_arn(event) == "arn:aws:iam::1:user/a"
    assert get_user_arn({}) == "unknown"
    assert get_user_arn({"requestContext": {"identity": {"userArn": None}}}) == "unknown"
